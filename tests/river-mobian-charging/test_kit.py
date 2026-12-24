#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The PC side, build/mobian-charging/mobian-charging.sh: whole commands in a scratch copy of the repo against a made-up phone that has two
systems with different host keys and two fastboots. What Mobian runs from this script is run by dash and GNU tools. Runs only in the closed
namespace of the controller's tests: no network, no real ssh or fastboot, no sound."""
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
import time
import unittest

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "tests/river-charge-controller/own-charge"))
import sandbox      # noqa: E402

X15, X12 = "7.1.3-riverX15-gdfd7223a42f1", "7.1.3-riverX12-g91c551eeacd7"
KIT, NURA = "build/mobian-charging", "build/riverX15-charging"
RECORD = "devices/river/approvals/mobian-charging.md"
IMAGE = {X15: f"{KIT}/out/river-mobian-X15.img", X12: "build/mobian/out/river-mobian-boot.img"}
LOADER = "artifacts/river/lk2nd-forcefastboot/lk2nd-23.1-forcefastboot-msm8953.img"
MODULES = f"artifacts/river/riverX15/modules-{X15}.tar"
SHARED = '''#!/usr/bin/env python3
import fcntl, json, os, subprocess, sys, time
at = os.environ["FAKE"]
lock = open(at + "/lock", "a"); fcntl.flock(lock, fcntl.LOCK_EX)       # "start" and another command ask at the same time
def load(): return json.load(open(at + "/phone.json"))
def save(p): json.dump(p, open(at + "/phone.new", "w")); os.rename(at + "/phone.new", at + "/phone.json")
p = load()
def out(text): sys.stdout.write(text)
def go(where):      # another system or fastboot answers from now on
    p["log"].append(where); p["at"] = where
    if where == "nura":
        p["nura_boot"] += "x"
        if p["nura_finds"]: p["log"].append("nura found 01")
'''
# State in phone.json; what a command does is decided by the text it contains
SSH = SHARED + '''
host = next(i for i, a in enumerate(sys.argv) if "@172.16.42.1" in a)
cmd, user = " ".join(sys.argv[host + 1:]), sys.argv[host].split("@")[0]
keys = [a for a in sys.argv if a.startswith("UserKnownHostsFile=")][0]     # ssh takes the first
assert keys.endswith("build/mobian/known_hosts" if user == "mobian" else "devices/river/.known_hosts"), keys
name = "mobian" if user == "mobian" else "nura"
if p["at"] == "dead" and p["dead_for"]:
    p["dead_for"] -= 1
    if not p["dead_for"]: go("nura")
    save(p)
if p["at"] != name: sys.exit(255)
open(at + "/ssh.log", "a").write(name + ": " + cmd.replace("\\n", " ") + "\\n")
import shlex
words = shlex.split(cmd)
for i, word in enumerate(words[:-1]):       # what a shell on the phone gets is a program that dash can read
    if word in ("-c", "-ec") and words[i - 1] == "sh":
        q = subprocess.run(["dash", "-n", "-c", words[i + 1]], capture_output=True, text=True)
        if q.returncode: open(at + "/unknown", "a").write(q.stderr + words[i + 1] + "\\n")
def reading(enable, uv, boot, release):
    out(f"1006: {'03' if enable else '47'}\\n1042: {enable:02x}\\n1061: 06\\n1107: 0a\\n1310: {p['cable']}\\nvoltage_now {uv}\\ncurrent_now {290000 if enable else p['load']}\\n"
        f"temp {p['temp']}\\nuptime 500\\nboot {boot}\\nrelease {release}\\n")
def restart(clean):
    p["before"], p["before_boot"] = p["journal"], p["boot"]
    if p["enable"]: p["before"] += "charging off: the program ends\\ncharging off verified\\n" * clean
    if clean and p["driver"]: p["before"] += p["unload"]
    if not clean and p["enable"]: p["session"] = 1
    p["driver"] = p["enable"] = 0
    if p["trial"]: p["trial"] = 0; p["placed"] = ""
    go("dead" if p["lost"] else "river" if p["sticks"] else "nura")
def shell(text, stdin=None):     # as Mobian's sudo runs it: dash and GNU tools, on made-up paths
    for a, b in (("/usr/lib/modules", at + "/card/modules"), ("/tmp/river-", at + "/card/tmp-river-"), ("/proc/sys/vm/drop_caches", at + "/card/caches"), ("sh -ec", "dash -ec")):
        text = text.replace(a, b)
    text = text.replace("sudo -S -p '' ", "")
    q = subprocess.run(["dash", "-c", text], stdin=stdin or subprocess.DEVNULL, capture_output=True, text=True, env={"PATH": at + "/bin:/usr/bin:/bin"})
    out(q.stdout + q.stderr); return q.returncode
def really(text, *more, sh="dash"):     # the checks: run as they are, on a made-up root that shows the phone's present state
    import re, shutil
    r, files = at + "/root", {"proc/cmdline": "x modprobe.blacklist=a" + ",qcom_smbx" * (p["right_start"] != "list") + " y", "proc/sys/kernel/panic_on_oops": str(int(p["right_start"] != "oops"))}
    if name == "mobian":
        if p["driver"]: files["sys/module/qcom_smbx/x"] = ""
        if p["session"]: files["var/lib/river-charge/session"] = ""; files["var/lib/river-charge/fault"] = "the last charge did not end in an orderly way"
        if p["off"]: files["var/lib/river-charging/off"] = p["off"]
        if p["placed"] == "try": files["run/river-charging-try/x"] = ""
        if p["placed"] == "install": files["etc/systemd/system/river-charge.service"] = ""
    shutil.rmtree(r, ignore_errors=True); shutil.rmtree(at + "/phonebin", ignore_errors=True); os.mkdir(at + "/phonebin")
    for f, words in {**files, **{f: "" for f in (*p["extra"], *more)}}.items():
        os.makedirs(os.path.dirname(f"{r}/{f}"), exist_ok=True)
        if not f.endswith("/"): open(f"{r}/{f}", "w").write(words + "\\n")
    runs = 0 if p["driver"] and not p["session"] else 3
    for tool, words in (("systemctl", f'case "$*" in "is-active -q river-charging-trial.service") exit {0 if "trial" in p["extra"] else 3} ;; "is-active -q river-charge"*.service) exit {runs} ;;\\n'
                         f'"is-enabled suspend.target") echo {"static" if p["right_start"] == "sleep" else "masked"}; exit 1 ;; "is-enabled river-charge.service") echo enabled ;; *) echo "systemctl $*" >> {at}/unknown; exit 98 ;; esac'),
                        ("df", f'/usr/bin/df "$@" > /dev/null || exit; echo Avail; echo "  {5000 if p["room"] else 1000}"'),       # the real one judges the options
                        ("findmnt", f'/usr/bin/findmnt "$@" > /dev/null || exit; case "$*" in *LABEL*) echo {p["label"]} ;; *) echo {p["tmp"]} ;; esac')):
        open(f"{at}/phonebin/{tool}", "w").write("#!/bin/sh\\n" + words + "\\n"); os.chmod(f"{at}/phonebin/{tool}", 0o755)
    text = re.sub(r"(?<= )/(sys|proc|var|run|etc)/", rf"{r}/\\1/", re.sub(r"^sudo -S -p (''|\\"\\") ", "", text))
    if sh != "dash": text = re.sub("^sh ", sh + " ", text)
    q = subprocess.run([*sh.split(), "-c", text], stdin=subprocess.DEVNULL, capture_output=True, text=True, env={"PATH": at + "/phonebin:/usr/bin:/bin"})
    if re.sub("grep: .*: No such file or directory\\n", "", q.stderr): open(at + "/unknown", "a").write(q.stderr + text + "\\n")     # a check with a mistake in it would look like a "no"
    return q.returncode
if name == "nura":
    if "for a in 1006 1042" in cmd: reading(p["nura_enable"], p["uv"] + 85000 * p["nura_enable"], p["nura_boot"], X15)
    elif cmd == "uname -r": out(p["nura_kernel"] + "\\n")
    elif "for m in /sys/module/river_pmi632*" in cmd: sys.exit(really(cmd, sh="busybox sh"))
    elif "blkid" in cmd: out("RIVERMOBIAN\\n" if p["card"] else "")
    elif "reboot bootloader" in cmd: go("river" if p["leaves"] else "nura")
    elif "journalctl -b 0" in cmd: out(f"charger at the start: 1042: {p['nura_finds']:02x} 1061: 14 \\n" + ("FAULT: charge enable was on at the start of the phone; it is off now\\n" if p["nura_finds"] else "driver loaded and armed, charging off\\n"))
    else: open(at + "/unknown", "a").write("nura: " + cmd + "\\n"); sys.exit(98)
elif cmd == "cat /etc/river-mobian-root": out(p["uuid"] + "\\n")
elif cmd == "uname -r": out(p["kernel"] + "\\n")
elif "for a in 1006 1042" in cmd:
    if p["driver"] and p["starts"] and not p["enable"]: p["enable"] = 1; p["journal"] += "charging on, from 3950 mV at rest, 27.0 C\\n"
    reading(p["enable"], p["uv"], p["boot"], p["kernel"])
elif cmd.startswith("umask 077; cat > /tmp/river-modules.tar"): sys.exit(shell(cmd.replace("cat >", "head -c 100 >" if p["cut"] else "cat >"), sys.stdin.buffer))
elif cmd.startswith("cat > /tmp/river-modules.sha256"): sys.exit(shell(cmd, sys.stdin.buffer))
elif "MODULES-THERE" in cmd: sys.exit(shell(cmd))
elif "tar -xf - -C /tmp/river-charging" in cmd:
    if not p["stage"]: out("no\\n"); sys.exit(1)
    sys.exit(shell(cmd, sys.stdin.buffer))
elif "LABEL /" in cmd or "grep -qx test /var/lib/river-charging/off" in cmd or "grep -q orderly" in cmd or "test ! -e /run/river-charging-try" in cmd: sys.exit(really(cmd))
elif "rmdir /run/river-charging-try" in cmd: sys.exit(really(cmd, *("run/river-charging-try/" + f for f in ("trial.sh", "sbin/", "lib/"))))
elif "cat fault" in cmd:
    really(cmd, *("var/lib/river-charge/" + f for f in ("fault", "faults", "session", "stopped", "count")), *("var/lib/river-charging/" + f for f in ("off", "loading", "loaded")))
    left = [f for _, _, names in os.walk(at + "/root/var") for f in names]
    if left: open(at + "/unknown", "a").write(f"left on the card: {left}\\n")
    p["session"] = 0
elif "cut -d. -f1 /proc/uptime" in cmd: out("500\\n")
elif cmd == "cat /proc/sys/kernel/random/boot_id": out(p["boot"] + "\\n")
elif "panic_on_oops" in cmd: sys.exit(really(cmd))
elif "river-trial " in cmd: p["minutes"].append(int(cmd.split()[-1]))
elif "place.sh" in cmd: p["placed"] = cmd.split()[-1]; p["off"] = "placed"; p["session"] = 0; out("PLACED, switched off\\n" if p["place"] else "REFUSED: x\\n")
elif "river-charge-driver settings" in cmd: out("".join(f"{a:04x}: {(p['drift'] if a == 0x1370 else 0):02x}\\n" for a in (0x1042,0x1061,0x1070,0x1340,0x1342,0x1362,0x1365,0x1366,0x1370,0x1380,0x1651,0x1653)))
elif "systemd-run" in cmd: p["trial"] = 1; p["running"] = 3
elif "cat /run/river-charging-trial.log" in cmd:
    p["running"] -= 1
    out("1 start\\n2 PASS on: x\\n")
    if p["running"] <= 0:
        if p["trial_ends"] == "gone": restart(0); save(p); sys.exit(255)
        out("3 TRIAL PASSED\\n4 TRIAL END\\n" if p["trial_ends"] == "ok" else "3 TRIAL FAILED: made up\\n4 TRIAL END\\n"); p["drift"] = p["drift_after"]
elif "/river-charging " in cmd and "switch-exit" in cmd:
    word = cmd.rsplit("$T/river-charging ", 1)[1].split(";")[0]
    p["words"].append(word)
    if word == "status" and p["count"]: out(p["count"])
    if not p["placed"]: out("NOT-THERE\\n"); save(p); sys.exit(9)
    if word == "off" or word == "test-off" and p["off"] != "off": p["off"] = word.replace("test-off", "test")
    if word in ("off", "test-off", "remove"):
        if not p["stuck"]: p["enable"] = 0
        p["driver"] = 0
        if word == "remove": p["placed"] = ""; p["trial"] = 0
    if word == "kit-on" and word not in p["fails"]: p["driver"], p["session"], p["off"] = 1, 0, ""
    out(f"switch-exit {1 if p['stuck'] or word in p['fails'] else 0}\\n")
elif "faults clear" in cmd: p["session"] = 0
elif "journalctl -b 0" in cmd: out(p["journal"])
elif "journalctl -b " in cmd and "-k" not in cmd.split(): out(p["before"] if cmd.split("-b ")[1].split()[0] == p["before_boot"].replace("-", "") else "")
elif "journalctl" in cmd: pass
elif "sysrq" in cmd: restart(0)
elif "systemctl reboot" in cmd: restart(1)
elif "systemctl is-active -q river-charge.service &&" in cmd or "is-enabled river-charge.service" in cmd: rc = really(cmd); save(p); fcntl.flock(lock, fcntl.LOCK_UN); time.sleep(p["slow"]); sys.exit(rc)
elif "river-first-boot-check" in cmd: pass
elif "qrtr-lookup" in cmd: pass
elif cmd.startswith("uname -r; for s in"): out("display\\n")
else: open(at + "/unknown", "a").write("mobian: " + cmd + "\\n"); sys.exit(98)
save(p)
'''.replace("X15)", f'"{X15}")')
FASTBOOT = SHARED + '''
if p["at"] not in ("river", "lk2nd-msm8953"): sys.exit(1)
a = sys.argv[1:]
if a == ["devices"]: out("made-up fastboot\\n")
elif a == ["getvar", "product"]: sys.stderr.write("product: " + p["at"] + "\\n")
elif a == ["reboot"]: p["fastboot_reboots"] += 1; go("nura")
elif a[0] == "boot" and "lk2nd" in a[1]:
    if p["wrong"] == "loader": sys.exit(1)
    go("lk2nd-msm8953")
elif a[0] == "boot":
    if p["wrong"] == "image": sys.exit(1)
    p["image"] = a[1]
    if p["wrong"] == "hangs": p["dead_for"] = 70; go("dead")       # until its watchdog restarts it
    else:
        p["kernel"] = "X15" if "X15" in a[1] else "X12"; p["boot"] += "-m"
        find = f"charger at the start: 1042: {p['mobian_finds']:02x} 1061: 14 \\n"
        if p["placed"] == "install" and p["kernel"] == "X15":
            if p["session"]: p["driver"] = p["loads_after_crash"]; find += "driver not loaded: the last charge did not end in an orderly way\\nFAULT: x\\n"
            elif p["off"]: find += "driver not loaded: switched off\\n"
            else: p["driver"] = 1; find += "driver loaded and armed, charging off, 14 s after the start of the phone\\n"
        p["journal"] = find; p["image_boots"] += 1; go("mobian")
else: sys.exit(97)
save(p)
'''.replace('"X15" if "X15" in a[1] else "X12"', f'"{X15}" if "X15" in a[1] else "{X12}"').replace('p["kernel"] == "X15"', f'p["kernel"] == "{X15}"')
PHONE = dict(at="nura", nura_kernel=X15, nura_boot="n", nura_enable=1, extra=[], label="RIVERMOBIAN", tmp="tmpfs", count="", nura_finds=0, mobian_finds=0, card=1, leaves=1, wrong="", kernel=X15, boot="b-1", uuid="", uv=3950000, load=0, temp=270,
             cable="10", enable=0, driver=0, session=0, placed="", off="", starts=1, stuck=0, fails=[], words=[], minutes=[], journal="", before="", before_boot="", unload="driver unloaded, charging off, settings as before\n",
             lost=0, sticks=0, cut=0, stage=1, room=1, right_start=1, place=1, drift=10, drift_after=10, trial=0, running=0, trial_ends="ok", loads_after_crash=0, slow=0, image="", image_boots=0,
             fastboot_reboots=0, dead_for=0, log=[])
ON = dict(at="mobian", placed="install", driver=1, journal="charger at the start: 1042: 00\ndriver loaded and armed, charging off\n")


class Kit(unittest.TestCase):
    def setUp(self):
        self.t = t = Path(tempfile.mkdtemp(prefix="mobc-kit-"))
        self.addCleanup(shutil.rmtree, t, ignore_errors=True)
        r = self.repo = t / "repo"
        self.names = [f.split(None, 1)[1] for f in (REPO / KIT / "SHA256SUMS").read_text().splitlines()]
        for f in self.names:
            (r / f).parent.mkdir(parents=True, exist_ok=True)
            if f.endswith((".img", "modules.sha256")): (r / f).write_text(f)
            else: shutil.copy(REPO / f, r / f)
        if "MOBC_BREAK" in os.environ:      # test_broken.py: one protection taken out
            old, new = json.loads(os.environ["MOBC_BREAK"])
            text = (r / KIT / "mobian-charging.sh").read_text()
            assert old in text
            (r / KIT / "mobian-charging.sh").write_text(text.replace(old, new))
        for d in ("build/river-charge-own/state", f"{NURA}/state", "devices/river/approvals", "build/mobian/in", str(Path(LOADER).parent), str(Path(MODULES).parent)):
            (r / d).mkdir(parents=True, exist_ok=True)
        (r / "devices/river/private.md").write_text("sudo PIN: `0000`\n")
        m = r / "build/mobian"
        uuid = "11111111-2222-3333-4444-555555555555"
        (m / "in/ids").write_text(f"ROOT_UUID={uuid}\nMACHINE_ID=0\n"); (m / "screen-password.txt").write_text("0\n"); (m / "start.sh").write_text("\n"); (m / "card-write.log").write_text("card ready: x\n")
        (r / LOADER).write_text("loader\n")
        (r / "artifacts/SHA256SUMS").write_text(f"{self.sum(r / LOADER)}  {LOADER.removeprefix('artifacts/')}\n")
        files = {"kernel/drivers/a.ko": b"a", "kernel/drivers/power/supply/qcom_smbx.ko": b"driver", "modules.dep": b"dep", "modules.dep.bin": b"bin"}
        with tarfile.open(r / MODULES, "w") as tar:
            for n, data in files.items():
                i = tarfile.TarInfo(f"{X15}/{n}"); i.size = len(data); i.mode = 0o664; tar.addfile(i, io.BytesIO(data))
            i = tarfile.TarInfo(f"{X15}/build"); i.type = tarfile.SYMTYPE; i.linkname = "/x"; tar.addfile(i)
        (r / KIT / "out/modules.sha256").write_text("".join(f"{hashlib.sha256(d).hexdigest()}  ./{n}\n" for n, d in sorted(files.items())))
        (r / NURA / "SHA256SUMS").write_text("nura\n")
        (r / NURA / "state/passed-crash").write_text(self.sum(r / NURA / "SHA256SUMS") + "\n")
        self.state = r / KIT / "state"
        self.state.mkdir()
        self.sum_again()
        (t / "bin").mkdir(); (t / "card/modules" / X12).mkdir(parents=True)
        for name, text in (("ssh", SSH), ("fastboot", FASTBOOT), ("sleep", "#!/bin/sh\nexec /usr/bin/sleep 0.02\n"), ("sync", "#!/bin/sh\n"),
                           ("depmod", f"#!/bin/sh\numask 022\necho new > {t}/card/modules/$1/modules.dep.bin\n")):
            (t / "bin" / name).write_text(text); (t / "bin" / name).chmod(0o755)
        self.phone(**{**PHONE, "uuid": uuid})
        self.uuid = uuid

    @staticmethod
    def sum(path):
        return subprocess.run(["sha256sum", path], capture_output=True, text=True, check=True).stdout.split()[0]

    def sum_again(self, approval="approved 2026-12-24 by a test", crash="Forced crash: approved by a test"):
        sums = subprocess.run(["sha256sum", *self.names], cwd=self.repo, capture_output=True, text=True, check=True).stdout
        (self.repo / KIT / "SHA256SUMS").write_text(sums)
        self.total = self.sum(self.repo / KIT / "SHA256SUMS")
        (self.repo / RECORD).write_text(f"# x\n\nApproval: {approval}\n{crash}\n\n`{self.total}`\n")

    def phone(self, **values):
        now = json.loads((self.t / "phone.json").read_text()) if (self.t / "phone.json").exists() else {}
        (self.t / "phone.json").write_text(json.dumps({**now, **values}))

    def again(self, **values):
        self.phone(**{**PHONE, "uuid": self.uuid, **values})

    def now(self, name=None):
        for _ in range(50):
            try:
                p = json.loads((self.t / "phone.json").read_text())
                return p[name] if name else p
            except (ValueError, FileNotFoundError):
                time.sleep(0.01)

    def passed(self, *names):
        for n in names:
            (self.state / f"passed-{n}").write_text((self.sum(self.repo / KIT / "out/modules.sha256") if n == "prepare" else self.total) + "\n")

    def has(self, name): return (self.state / name).exists()

    def env(self, **env):
        return {**os.environ, "PATH": f"{self.t}/bin:/usr/bin:/bin", "FAKE": str(self.t), "POLL_S": "0", "SETTLE_S": "0", "REPORT_S": "0", "SAFE_S": "5", "BACK_S": "8", "TRY_S": "20", **env}

    def run_kit(self, *args, rc=0, says="", **env):
        p = subprocess.run(["bash", f"{KIT}/mobian-charging.sh", *args], cwd=self.repo, capture_output=True, text=True, timeout=120, env=self.env(**env))
        self.assertEqual(p.returncode, rc, p.stdout + p.stderr)
        self.assertIn(says, p.stdout, p.stderr)
        self.assertFalse((self.t / "unknown").exists() and (self.t / "unknown").read_text())
        if args[0] != "check":
            self.assertIn(f"FINAL {args[0]}: ", p.stdout.strip().splitlines()[-1])
        return p.stdout

    def start(self, *args, until="Mobian runs", **env):
        """'start' as it is used: beside the others, until the phone is home."""
        p = subprocess.Popen(["bash", f"{KIT}/mobian-charging.sh", "start", *args], cwd=self.repo, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=self.env(**env))
        self.addCleanup(lambda: (p.poll() is None and p.kill(), p.wait(), p.stdout.close()))
        self.said = ""
        for line in p.stdout:
            self.said += line
            if until in line: return p
        self.fail(self.said)

    def home(self, p, rc=0):
        said = p.communicate(timeout=60)[0]
        self.assertEqual(p.returncode, rc, said)
        self.assertIn("FINAL start: Nura is back", said)
        self.assertEqual(self.now("at"), "nura")
        return said

    def untouched(self): self.assertFalse((self.t / "ssh.log").exists())

    def watched(self):
        """Only the lock that 'start' holds."""
        import fcntl
        self.lock = open(self.state / "watch.lock", "a"); fcntl.flock(self.lock, fcntl.LOCK_EX); self.addCleanup(self.lock.close)

    # ---------------------------------------------------------------------------------------------

    def test_the_way_through(self):
        self.assertIn("prepare: may run\nstart: 'prepare' has not put", self.run_kit("check")); self.untouched()
        self.run_kit("start", rc=3, says="'prepare' has not put"); self.untouched()
        p = self.start("12", until="watching until")
        self.assertEqual((self.now("image"), self.now("kernel")), (IMAGE[X12], X12))
        self.run_kit("prepare", says="every file as recorded")
        card = self.t / "card/modules"
        self.assertEqual(sorted(x.name for x in card.iterdir()), sorted((X12, X15)))
        self.assertFalse((card / X15 / "build").is_symlink())
        self.assertEqual((card / X15 / "modules.dep").stat().st_mode & 0o777, 0o644)
        self.run_kit("prepare", says="every file as recorded")               # a second run only checks
        self.run_kit("home", says="the 'start' that runs watches it")
        self.home(p)
        p = self.start(until="watching until")
        self.assertEqual((self.now("image"), self.now("kernel")), (IMAGE[X15], X15))
        self.assertNotIn("note:", self.run_kit("try", says="FINAL try: PASSED"))
        self.assertEqual((self.now("words"), self.now("placed"), self.now("minutes")), (["remove"], "", [120]))
        staged = self.t / "card/tmp-river-charging"
        self.assertEqual((staged / "trial.sh").read_text(), (REPO / KIT / "phone/trial.sh").read_text())
        self.assertEqual((staged / "river-charge-guard").read_text(), (REPO / NURA / "phone/river-charge-guard").read_text())
        self.run_kit("enable", says="enabled and running")
        out = self.run_kit("restart", says="FIRST HALF PASSED")
        self.assertIn("charger as Nura found it: charger at the start: 1042: 00", out)
        self.assertFalse(self.has("passed-restart"))
        self.home(p)
        p = self.start(until="watching until")
        self.assertIn("FINAL restart: PASSED: restarted in the middle of a charge", self.said)
        self.assertTrue(self.has("passed-restart") and not self.has("pending"))
        self.run_kit("crash", says="FIRST HALF PASSED")
        self.home(p)
        p = self.start(until="watching until")
        self.assertIn("FINAL crash: PASSED", self.said)
        self.assertEqual((self.now("driver"), self.now("session"), self.has("off-next")), (1, 0, False))
        self.assertNotIn("That count", self.run_kit("status", says="display"))
        self.phone(count="the guard's count for this charge (s, mAh, 0.1 C at its start): s=3000\n")
        self.run_kit("status", says="sudo river-charge faults clear; sudo river-charging on")
        self.run_kit("off", says="charging is off, also over restarts")
        self.run_kit("remove", says="nothing of this kit is on Mobian but riverX15's modules")
        self.assertFalse(any(self.has(f"passed-{x}") for x in ("enable", "restart", "crash")))
        self.run_kit("home")
        self.assertIn("charger as it found it: charger at the start: 1042: 00", self.home(p))

    def test_gates(self):
        def refused(cmd, says): self.run_kit(cmd, rc=3, says=says); self.untouched()
        for word in ("pending", "approved\nApproval: pending"):
            self.sum_again(word); refused("prepare", "does not say 'Approval: approved'")
        self.sum_again()
        for cmd, before in (("try", "'prepare' has not put"), ("start", "'prepare' has not put"), ("enable", "'try' has not passed with"), ("restart", "'enable' has not passed with"), ("crash", "'restart' has not passed with")):
            refused(cmd, before)
        self.passed("prepare", "restart")
        for line in ("", "Forced crash: pending", "Forced crash: approved\nForced crash: pending"):      # the one line does not cover it
            self.sum_again(crash=line); refused("crash", "does not say 'Forced crash: approved'"); refused("enable", "'try' has not passed with")
        self.sum_again()
        for f in ("build/river-charge-own/state/stop", f"{NURA}/state/stop", f"{KIT}/state/stop"):
            (self.repo / f).write_text("made up\n"); refused("start", "until this is understood: made up"); (self.repo / f).unlink()
        (self.repo / NURA / "SHA256SUMS").write_text("changed\n"); refused("start", "the tests on Nura have not all passed"); (self.repo / NURA / "SHA256SUMS").write_text("nura\n")
        with open(self.repo / IMAGE[X15], "a") as f: f.write("#\n")
        refused("start", "a file is not the recorded one")
        sums = subprocess.run(["sha256sum", *self.names], cwd=self.repo, capture_output=True, text=True).stdout
        (self.repo / KIT / "SHA256SUMS").write_text(sums); refused("start", "the record does not name the sum")

    def test_start_refuses(self):
        self.passed("prepare")
        for change, says in (*((dict(extra=[x]), "a fault stands on Nura") for x in ("var/lib/river-charge/fault", "run/river-own", "sys/module/river_pmi632_off/x", "trial")), (dict(card=0), "no card with Mobian"), (dict(cable="00"), "the cable is not in"), (dict(nura_kernel="7.1.3-other"), "with a daily kernel"),
                             (dict(uv=4060000), "needs 3850000 to 4040000"), (dict(uv=3820000), "needs 3850000 to 4040000"), (dict(at="dead"), "with a daily kernel")):
            self.again(**change)
            self.run_kit("start", rc=3, says=says)
            self.assertEqual((self.now("at") in ("nura", "dead"), self.now("log")), (True, []), says)
        self.again(uv=3820000)              # for "prepare" the battery needs no charge that starts
        self.home_soon(self.start("12", until="watching until"))
        self.passed("restart"); self.again(uv=4060000)
        self.run_kit("start", rc=3, says="needs 3850000 to 4040000")        # "crash" is still to come
        self.sum_again(crash="Forced crash: left out")                      # "restart" was the last test: daily use
        self.home_soon(self.start(until="watching until")); (self.state / "passed-restart").unlink(); self.sum_again()
        self.again(); (self.repo / "build/mobian/card-write.log").write_text("card ready\nwriting 1\n")
        self.run_kit("start", rc=3, says="no finished write of the card")

    def home_soon(self, p, rc=0):
        self.run_kit("home", says="was asked to restart"); return self.home(p, rc)

    def test_start_fails_and_the_phone_comes_home(self):
        self.passed("prepare")
        for change, says, reboots in ((dict(leaves=0), "Motorola's fastboot did not appear", 0), (dict(wrong="loader"), "lk2nd did not load", 1), (dict(wrong="image"), "the Mobian image did not load", 1),
                                      (dict(wrong="hangs"), "Then read /sys/fs/pstore on Nura", 0)):
            self.again(**change)
            self.run_kit("start", rc=1, says=f"{says}; Nura is back")
            self.assertEqual((self.now("at"), self.now("fastboot_reboots")), ("nura", reboots))

    def test_stops_in_fastboot_on_the_way_home(self):
        self.passed("prepare")
        self.again(sticks=1)
        self.home_soon(self.start(until="watching until"))
        self.assertEqual(self.now("fastboot_reboots"), 1)

    def test_home_without_mobian(self):
        """'start' watches and the phone is on its way: nothing is restarted, and it says so."""
        self.watched()
        for at in ("river", "dead", "nura"):
            self.again(at=at)
            self.run_kit("home", rc=3, says="Mobian does not answer, so nothing was restarted")
        self.again(at="mobian")
        self.run_kit("home", says="was asked to restart")
        self.assertEqual(self.now("at"), "nura")

    def test_nobody_watches(self):
        self.passed("prepare", "try", "enable", "restart")
        for cmd in ("prepare", "try", "enable", "restart", "crash"):
            self.again(**ON)
            self.run_kit(cmd, rc=3, says="no 'start' or 'home' watches")
            self.assertEqual((self.now("words"), self.now("at")), ([], "mobian"))

    def test_on_nura_nothing_else_runs(self):
        self.passed("prepare", "try", "enable", "restart")
        for cmd in ("prepare", "try", "enable", "restart", "crash", "status"):
            self.run_kit(cmd, rc=3, says="Mobian does not answer")
        for cmd in ("off", "remove"):
            self.run_kit(cmd, rc=4, says=f"{NURA}/charging.sh off")
        self.assertNotIn("reboot", (self.t / "ssh.log").read_text())

    def test_prepare_fails(self):
        self.watched()
        for change, says in ((dict(cut=1), "copying failed"), (dict(room=0), "not the card"), (dict(label="NURA"), "not the card"), (dict(tmp="ext4"), "not the card"), (dict(uv=3700000), "a low battery")):
            self.again(at="mobian", kernel=X12, **change)
            self.run_kit("prepare", rc=3 if "failed" not in says else 1, says=says)
        self.again(at="mobian", kernel=X12)
        bad = self.t / "card/modules" / X15
        (bad / "kernel/drivers/power/supply").mkdir(parents=True); (bad / "modules.dep").write_text("dep"); (bad / "kernel/drivers/a.ko").write_text("spoilt")
        subprocess.run(["chmod", "-R", "u=rwX,go=rX", bad], check=True)
        self.run_kit("prepare", rc=1, says="not complete on the card")
        self.assertFalse(self.has("passed-prepare"))
        shutil.rmtree(bad); (self.t / "card/modules/new-riverX15").mkdir()      # cut short before
        self.run_kit("prepare", says="every file as recorded")

    def test_try_refuses(self):
        self.passed("prepare"); self.watched()
        for change, says in ((dict(kernel=X12), "does not run"), (dict(driver=1), "a charger module"), (dict(session=1), "an unfinished charge"), *((dict(right_start=x), "block list") for x in ("list", "oops", "sleep")), (dict(extra=["sys/module/river_pmi632_off/x"]), "a charger module"),
                             (dict(placed="install"), "is there already"), (dict(placed="try"), "is there already"), (dict(enable=1), "not ruled out"),
                             (dict(cable="00"), "cable"), (dict(uv=4041000), "at rest"), (dict(uv=3840000), "at rest"), (dict(temp=330), "17 to 32"), (dict(load=-200000), "the battery feeds the phone")):
            self.again(at="mobian", **change)
            self.run_kit("try", rc=3, says=says)
            self.assertEqual((self.now("placed"), self.now("words")), (change.get("placed", ""), []))

    def test_try_fails(self):
        self.passed("prepare"); self.watched()
        for change, rc, says in ((dict(trial_ends="failed"), 1, "charging is off: the trial: 3 TRIAL FAILED: made up"), (dict(drift_after=48), 1, "settings are not as before"),
                                 (dict(stage=0), 1, "nothing was started"), (dict(place=0), 1, "place: REFUSED: x"), (dict(trial_ends="gone"), 1, "the phone has gone back to Nura by itself")):
            self.again(at="mobian", **change)
            self.run_kit("try", rc=rc, says=says)
            self.assertFalse(self.has("passed-try"))
        self.assertTrue(self.has("off-next"))
        self.home_soon(self.other_window())
        self.again(at="mobian", session=1)                  # what a trial cut short leaves on the card
        self.run_kit("remove", says="nothing of this kit is on Mobian"); self.assertEqual(self.now("session"), 0)
        self.assertFalse(self.has("off-next"))              # nothing was installed, so nothing is to be switched off

    def other_window(self):
        self.lock.close()
        return self.start(until="watching until")

    def test_restart_fails_on_nura(self):
        """The first half: nothing on Mobian can be changed any more, so the next start does it first."""
        self.passed("prepare", "try", "enable", "restart"); self.watched()
        for cmd in ("restart", "crash"):
            for change, rc, says, stop in ((dict(nura_finds=1), 1, "Nura did not find charge enable off", True), (dict(lost=1), 4, "CHARGING OFF NOT VERIFIED after: Nura did not come back", True)):
                self.again(**ON, **change)
                self.run_kit(cmd, rc=rc, says=says)
                self.assertEqual((self.has("stop"), self.has("off-next"), self.has("pending")), (stop, True, False))
                self.run_kit("start", rc=3, says="until this is understood")
                (self.state / "stop").unlink()
        self.phone(at="nura", session=0, off="", nura_finds=0, lost=0)      # looked at and understood
        p = self.other_window()
        self.assertIn("switched off, because 'crash' did not pass", self.said)
        self.assertEqual((self.now("words")[-1], self.now("off"), self.now("driver"), self.has("off-next")), ("off", "off", 0, False))
        self.home_soon(p)

    def test_no_charge_no_restart(self):
        self.passed("prepare", "try", "enable", "restart"); self.watched()
        for cmd in ("restart", "crash"):
            self.again(**ON, starts=0)
            self.run_kit(cmd, rc=1, says="charging is off: NOT RUN: no charge started")
            self.assertEqual((self.now("words"), self.now("off"), self.now("at")), (["test-off"], "test", "mobian"))
            self.phone(starts=1)                            # and the next run switches on by itself
            self.run_kit(cmd, says="FIRST HALF PASSED")
            self.again(**{**ON, "driver": 0}, off="off")
            self.run_kit(cmd, rc=3, says="switched off by somebody")
            self.assertEqual(self.now("words"), [])
            (self.state / "pending").unlink()

    def test_second_half_fails(self):
        self.passed("prepare", "try", "enable", "restart")
        chain = "charging on, x\ncharging off: the program ends\ncharging off verified\ndriver unloaded, charging off, settings as before\n"
        for cmd, change, says, off, stop in (
                ("restart", dict(before=chain.replace("settings as before", "settings differ: x")), "no clean unload before the restart", "off", False),
                ("restart", dict(before=chain.replace("charging off verified\n", "")), "not in this order", "off", False),
                ("restart", dict(before=chain.replace("the program ends", "unplugged")), "had just ended by itself", "test", False),
                ("restart", dict(before=chain, off="placed"), "the driver was not loaded after the restart", "off", False),
                ("restart", dict(before=chain, mobian_finds=1), "Mobian did not find charge enable off", "off", True),
                ("crash", dict(session=0), "there should be a fault and no driver", "off", False),
                ("crash", dict(session=1, loads_after_crash=1), "there should be a fault and no driver", "off", False),
                ("crash", dict(session=1, fails=["kit-on"]), "it does not start again", "off", False)):
            with self.subTest(says=says):
                self.again(placed="install", before_boot="b-1", starts=0, **change)
                (self.state / "pending").write_text(f"{cmd} b-1\n")
                p = self.start(until="watching until")
                self.assertIn(f"FINAL {cmd}: NOT PASSED, charging is off: ", self.said)
                self.assertIn(says, self.said)
                self.assertEqual((self.now("off"), self.now("driver"), self.has("stop"), self.has("pending"), self.now("minutes")), (off, 0, stop, False, [20]))
                self.home_soon(p, rc=1)
                if stop: (self.state / "stop").unlink()

    def test_off_not_verified(self):
        """Then Mobian is sent to Nura, whose first step ends a charge."""
        self.passed("prepare")
        self.again(**ON, enable=1, stuck=1)
        self.run_kit("off", rc=4, says="CHARGING OFF NOT VERIFIED", SAFE_S="1")
        self.again(placed="install", stuck=1)               # the next start tries again, then goes home at once
        p = self.start(until="COULD NOT BE SWITCHED OFF, back to Nura")
        self.home(p, rc=4)
        self.assertTrue(self.has("off-next")); (self.state / "off-next").unlink()
        (self.state / "pending").write_text("crash b-1\n"); self.again(placed="install", stuck=1, enable=1)
        p = self.start(until="FINAL crash", SAFE_S="1")
        self.assertIn("CHARGING OFF NOT VERIFIED", self.said)
        self.home(p, rc=4)
        self.assertTrue(self.has("stop") and self.has("off-next"))

    def test_interrupted_on_the_pc(self):
        self.passed("prepare", "try", "enable", "restart"); self.watched()
        for cmd, how in (("restart", signal.SIGINT), ("crash", signal.SIGHUP), ("enable", signal.SIGTERM)):
            with self.subTest(cmd=cmd):
                self.again(**{**ON, "driver": int(cmd != "enable")}, starts=0, slow=3 if cmd == "enable" else 0)
                signal.signal(signal.SIGINT, signal.default_int_handler)
                p = subprocess.Popen(["bash", f"{KIT}/mobian-charging.sh", cmd], cwd=self.repo, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, start_new_session=True, env=self.env(SAFE_S="60"))
                self.addCleanup(p.stdout.close)
                if cmd == "enable":
                    end = time.monotonic() + 30
                    while "kit-on" not in self.now("words") and time.monotonic() < end: time.sleep(0.005)
                else:
                    while "waiting for a charge" not in p.stdout.readline(): self.assertIsNone(p.poll())
                while p.poll() is None:
                    os.killpg(p.pid, how) if how == signal.SIGINT else p.send_signal(how)
                    time.sleep(0.05)
                log = (self.state / "run.log").read_text().splitlines()[-1]
                self.assertIn(f"FINAL {cmd}: NOT PASSED, charging is off: {cmd} was interrupted on the PC", log)
                self.assertEqual((self.now("off"), self.now("driver"), self.now("enable")), ("off", 0, 0))


if __name__ == "__main__":
    sandbox.enter()
    unittest.main()
