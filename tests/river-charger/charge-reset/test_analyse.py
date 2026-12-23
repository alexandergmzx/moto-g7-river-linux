#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Verdicts for the simulated module's logs with made-up readings from the next boot."""
from pathlib import Path
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import analyse_reset  # noqa: E402
import test_reset  # noqa: E402

REGS = """panic_on_oops 1
1004: 02
1005: 80
1006: 47
1007: 08
100d: 00
1010: 00
1042: 00
1051: 2d
1061: 14
1070: 3c
1072: 01
110b: 95
1107: 0a
1215: 00
1310: 10
1315: 00
1340: 00
1362: 0c
1366: 02
1370: 0a
1380: c8
1610: 08
1615: 00
1618: 00
1651: 00
1653: 8f
voltage_now 3814000
current_now 0
temp 250
health Good
capacity 50
uptime 40.00
"""
OUT = REGS.replace("1310: 10", "1310: 00").replace("1107: 0a", "1107: 00")


def folder(root, log, kind, reset="yes", after=OUT, exit_rc=None, cut=None):
    d = Path(tempfile.mkdtemp(dir=root))
    lines = [f"river-charge-reset-run ID start kind={kind}"] + [x.split(" ", 1)[1] for x in log.splitlines()]
    if cut:
        lines = lines[:next(n for n, x in enumerate(lines) if cut in x)]
    if exit_rc is not None:
        lines.append(f"river-charge-reset-run ID exit rc={exit_rc}")
    records = [f"1.0 6,{n + 10},1,-;{x}\n" for n, x in enumerate(["river-charge-reset-run ID check", *lines])]
    old = "1.0 6,5,1,-;river reset: charging proven, next: power\n1.0 6,6,1,-;river reset: ABORT old run\n"
    (d / "kmsg-wifi.txt").write_text(old + "".join(records[::2]))       # each copy lost every other line
    (d / "kmsg-usb.txt").write_text("".join(records[1::2]) + "1.0 6,99")
    (d / "meta.txt").write_text(f"id=ID\nkind={kind}\nreset={reset}\nrelease_after=7.1.3-riverX12-g91c551eeacd7\n")
    (d / "regs-control.txt").write_text(OUT)
    (d / "regs-before.txt").write_text(REGS)
    if after is not None:
        (d / "regs-after.txt").write_text(after)
    return d


def main():
    with tempfile.TemporaryDirectory() as root:
        binary = test_reset.build(root)

        def log(*args):
            return subprocess.run([binary, *args], check=True, capture_output=True, text=True).stdout

        on = OUT.replace("1042: 00", "1042: 01")
        low = OUT.replace("1061: 14", "1061: 06")
        cases = [
            # kind, variant, code, verdict, folder options
            ("crash", "plain", 0, "LEFT OFF after the crash, with the panic stop", {}),
            ("crash", "plain", 0, "LEFT OFF after the crash", {"cut": "software stop"}),
            ("reboot", "plain", 0, "LEFT OFF after the reset (reboot), no software stop", {}),
            ("power", "key", 0, "LEFT OFF after the reset (power)", {}),
            ("reboot", "plain", 6, "LEFT ON after the reset (reboot)", {"after": on}),
            ("crash", "plain", 6, "LEFT ON after the reset (crash)", {"after": on}),
            ("power", "key", 6, "LEFT ON", {"after": on, "cut": "charging on"}),        # whatever the log shows
            ("reboot", "plain", 6, "LEFT ON", {"after": OUT.replace("1006: 47", "1006: 43")}),
            # enable 01 is ON in any state, but the words say whether the chip was charging
            ("reboot", "plain", 6, "cable out: enable set, but the chip is not charging at this reading, as the cable is out", {"after": on}),
            ("reboot", "plain", 6, "cable in: the chip is charging", {"after": REGS.replace("1042: 00", "1042: 01").replace("1006: 47", "1006: 03")}),
            ("reboot", "plain", 6, "cable in: enable set, but the chip is not charging at this reading.", {"after": REGS.replace("1042: 00", "1042: 01")}),
            ("reboot", "plain", 6, "although the enable is off", {"after": REGS.replace("1006: 47", "1006: 03")}),
            # the pulse's 300 mA setting: kept or renewed, both are findings
            ("reboot", "plain", 0, "LEFT OFF after the reset (reboot)", {"after": low}),
            ("crash", "plain", 0, "LEFT OFF after the crash", {"after": low}),
            ("reboot", "plain", 4, "1061 14->28", {"after": OUT.replace("1061: 14", "1061: 28")}),
            ("power", "plain", 4, "1061 14->06", {"reset": "no", "after": REGS.replace("1061: 14", "1061: 06"), "exit_rc": 1}),
            ("reboot", "plain", 1, "cable was in", {"after": REGS.replace("1107: 0a", "1107: 00")}),
            ("reboot", "plain", 1, "cable was unknown", {"after": OUT.replace("1310: 00\n", "")}),
            ("reboot", "plain", 1, "does not show real charging", {"cut": "charging proven"}),
            ("reboot", "nocurrent", 1, "no charge current", {}),
            ("power", "plain", 1, "no reset in the window", {}),                        # reset only after the stop
            ("power", "plain", 1, "ABORTED, no reset: no reset in the window", {"reset": "no", "after": REGS, "exit_rc": 1}),
            ("power", "stuck", 4, "NOT VERIFIED", {"reset": "no", "after": REGS, "exit_rc": 1}),
            ("reboot", "plain", 4, "SETTINGS DIFFER, charge enable is off: 1070 3c->50", {"after": OUT.replace("1070: 3c", "1070: 50")}),
            ("reboot", "plain", 0, "LEFT OFF", {"after": OUT.replace("1366: 02", "1366: 03")}),
            ("reboot", "plain", 4, "SETTINGS DIFFER", {"after": OUT.replace("1653: 8f\n", "")}),
            ("reboot", "plain", 3, "NO ANSWER: the phone did not come back", {"reset": "unknown", "after": None}),
            ("reboot", "plain", 3, "NO ANSWER: the registers were not read", {"after": None}),
            ("reboot", "plain", 3, "NO ANSWER", {"after": OUT.replace("1042: 00\n", "")}),
            ("report", "plain", 0, "REHEARSAL OK", {"reset": "no", "after": REGS, "exit_rc": 0}),
            ("report", "plain", 1, "REHEARSAL FAILED", {"reset": "no", "after": REGS}),
            ("report", "plain", 1, "REHEARSAL FAILED", {"after": OUT, "exit_rc": 0}),
        ]
        for kind, variant, code, said, options in cases:
            got, text = analyse_reset.analyse(folder(root, log(kind, variant), kind, **options))
            assert got == code and said in text[-1], (kind, variant, options.keys(), got, text)
        # the finding about 1061 is in the report
        for after, word in ((low, "still 06, so the charger's settings survived"), (OUT, "14, was 06 before the reset")):
            got, text = analyse_reset.analyse(folder(root, log("reboot", "plain"), "reboot", after=after))
            assert got == 0 and any(word in x for x in text), text
        # current in the log, but the state is not a charging one: no proof of charging
        stopped = log("reboot", "plain").replace("1006=43", "1006=47")
        got, text = analyse_reset.analyse(folder(root, stopped, "reboot"))
        assert got == 1 and "does not show real charging" in text[-1], text
        # a crash of its own before the key press is not the wanted reset
        crash = log("power", "key") + "1 Kernel panic - not syncing: Oops\n"
        got, text = analyse_reset.analyse(folder(root, crash, "power"))
        assert got == 1 and "crashed by itself" in text[-1], text
    print(f"PASS: charge-reset verdicts: {len(cases) + 4} cases")


if __name__ == "__main__":
    main()
