#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The radio app's window on a hidden display (weston, headless): no window on this desktop, no sound.

Needs weston, dbus-run-session and the GTK 4 and libadwaita typelibs. If the typelibs are not installed they
are looked for in build/river-apps/gi (docs/guides/phone-apps.md). Skipped when something is missing.
"""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
GI = HERE.parents[1] / "build/river-apps/gi/root/usr/lib/x86_64-linux-gnu/girepository-1.0"
env = {k: v for k, v in os.environ.items() if k not in ("DISPLAY", "WAYLAND_DISPLAY", "PULSE_SERVER")}
if GI.is_dir():
    env["GI_TYPELIB_PATH"] = str(GI)
probe = "import gi; gi.require_version('Gtk','4.0'); gi.require_version('Adw','1')"
missing = [t for t in ("weston", "dbus-run-session") if not shutil.which(t)]
if missing or subprocess.run([sys.executable, "-c", probe], env=env, capture_output=True).returncode:
    print("radio window: SKIPPED, needs", ", ".join(missing) or "the GTK 4 typelibs")
    sys.exit(0)

with tempfile.TemporaryDirectory() as t:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(t)
    out.mkdir(parents=True, exist_ok=True)
    for d in ("run", "data", "config"):
        Path(t, d).mkdir(mode=0o700)
    env |= {"XDG_RUNTIME_DIR": f"{t}/run", "XDG_DATA_HOME": f"{t}/data", "XDG_CONFIG_HOME": f"{t}/config",
            "GSK_RENDERER": "cairo", "GDK_BACKEND": "wayland", "GSETTINGS_BACKEND": "memory", "GTK_A11Y": "none"}
    weston = subprocess.Popen(["weston", "--backend=headless", "--socket=hidden", "--width=540", "--height=1200",
                               "--idle-time=0", "--no-config"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        end = time.monotonic() + 10
        while not Path(t, "run/hidden").exists() and time.monotonic() < end:
            time.sleep(0.05)
        p = subprocess.run(["dbus-run-session", "--", sys.executable, HERE / "radio_window.py", out],
                           env=env | {"WAYLAND_DISPLAY": "hidden"}, timeout=90)
    finally:
        weston.terminate()
        weston.wait()
sys.exit(p.returncode)
