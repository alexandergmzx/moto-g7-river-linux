#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Run commands, one per argument, in the Nura/postmarketOS initramfs debug shell.

Usage: scripts/debugshell-run.py [--host 172.16.42.1] 'cmd1' 'cmd2' ...

Prints each command, its output and exit status; stops at the first non-zero
status. The debug shell answers telnet on port 23 (hold Volume Down at the boot
splash). Commands run as root on the phone: review them before running.
"""
import argparse, importlib.util, os, sys

here = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("dsb", os.path.join(here, "debugshell-backup.py"))
dsb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dsb)

ap = argparse.ArgumentParser()
ap.add_argument("--host", default="172.16.42.1")
ap.add_argument("cmds", nargs="+")
a = ap.parse_args()

sh = dsb.Shell(a.host)
for c in a.cmds:
    st, out = sh.run(c, timeout=120)
    print(f"$ {c}\n{out}\n[exit {st}]")
    if st != 0:
        sys.exit(1)
