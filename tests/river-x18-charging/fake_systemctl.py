#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""systemctl for test_units.py: the phone's units, run by this PC's own user systemd under other names.

Changed in the copies: names get a prefix, paths go below the made-up root, the kernel's name is the PC's, waiting times are shorter,
and folders that systemd would make in the home folder are left out. Everything else is the unit as the phone gets it.
Anything that would act on this PC (suspend, reboot) is refused.
"""
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT, PRE = Path(os.environ["RIVER_ROOT"]), os.environ["RIG_PREFIX"]
HERE = Path(f"/run/user/{os.getuid()}/systemd/user")
REAL = ["/usr/bin/systemctl", "--user"]


def copy_units():
    # A made-up phone with another kernel: then no unit's condition may find riverX18 or riverX15
    runs = (ROOT / "proc/sys/kernel/osrelease").read_text().strip()
    want = {}
    for base in (ROOT / "etc/systemd/system", ROOT / "run/systemd/system"):
        for f in sorted(base.rglob("*")):
            if f.is_file() and f.name.endswith((".service", ".conf")):
                want[PRE + str(f.relative_to(base))] = f.read_text()
    for old in HERE.glob(PRE + "*"):
        for f in ([old] if old.is_file() else [*old.iterdir()]):
            if str(f.relative_to(HERE)) not in want:
                f.unlink()
        if old.is_dir() and not any(old.iterdir()):
            old.rmdir()
    for name, text in want.items():
        text = re.sub(r"(?m)^(Requires|BindsTo|After|Before|Wants)=(.*)$", lambda m: m[0].replace("river-charge", PRE + "river-charge"), text)
        for k in ("7.1.3-riverX18", "7.1.3-riverX15-gdfd7223a42f1"):       # the one that runs becomes the PC's, the other a kernel that nobody has
            text = re.sub(rf"(?m)^(ConditionKernelVersion=[|!]){re.escape(k)}$", rf"\g<1>{os.uname().release if runs == k else 'another-kernel'}", text)
        assert "riverX" not in "".join(x for x in text.splitlines() if x.startswith("ConditionKernelVersion")), text
        text = re.sub(r"(?<![\w/])(!?)(/run/river-charging-try|/usr/local|/var/lib)/", rf"\1{ROOT}\2/", text)
        text = re.sub(r"(?m)^(StateDirectory|RuntimeDirectory|RuntimeDirectoryPreserve|WantedBy|RequiresMountsFor|SyslogIdentifier)=.*\n", "", text)
        for a, b in (("RestartSec=10", "RestartSec=1"), ("WatchdogSec=12", "WatchdogSec=3"), ("WatchdogSec=30", "WatchdogSec=3")):
            text = text.replace(a, b)
        if "\n[Service]\n" in text and name.endswith(".service"):
            env = "".join(f"Environment={k}={os.environ[k]}\n" for k in ("PATH", "RIVER_ROOT", "TICK", "SYSTEMCTL", "RIG_PREFIX"))
            text = text.replace("\n[Service]\n", f"\n[Service]\n{env}StandardOutput=append:{ROOT}/journal\nStandardError=append:{ROOT}/journal\n")
        path = HERE / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)


args = [PRE + a if a.startswith(("river-charge", "river-charging")) else a for a in sys.argv[1:]]
verb = next(a for a in args if not a.startswith("-") and a != "KILL")
with open(ROOT / "systemctl.log", "a") as log:
    log.write(" ".join(sys.argv[1:]) + "\n")
if verb == "daemon-reload":
    copy_units()
elif verb in ("enable", "disable", "is-enabled"):
    names = [a for a in args if a.startswith(PRE)]
    book = ROOT / "enabled"
    on = set(book.read_text().split()) if book.exists() else set()
    if verb == "is-enabled":
        print("enabled" if on >= set(names) else "disabled")
        sys.exit(0 if on >= set(names) else 1)
    book.write_text("\n".join(sorted(on | set(names) if verb == "enable" else on - set(names))))
    sys.exit(0)
elif verb not in ("start", "stop", "is-active", "reset-failed", "kill", "show"):
    sys.exit(f"REFUSED here: {verb}")
sys.exit(subprocess.run(REAL + args).returncode)
