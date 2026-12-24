#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The made-up phone of ../own-charge/fake.py with a cable that can be pulled and plugged back in (ask "unplug", "plug").

More faults for $SIM: "wifidies" (Wi-Fi goes with the cable and stays away), "stayson" (the driver does not end the charge at the pull),
"nonew" (the controller hangs at "wait" after the replug: another charger type is detected), "backon" (charge enable comes on with the cable out),
"crashout" (the phone restarts while the cable is out), "warmout" (the battery is warm while the cable is out), "iclout" and "limout" (the
effective and the configured input limit read high while the cable is out), "weak=N" (150 mA only, N s after the first start), "weakagain" (the
same after the replug), "waits=N" (another charger type is detected for the first N s). "frozen" (the controller
hangs from the pull on). ask "nowifi": Wi-Fi goes until the next restart.
"""
import importlib.util
from pathlib import Path
import sys

OWN = Path(__file__).resolve().parent.parent / "own-charge"
sys.path.insert(0, str(OWN))
spec = importlib.util.spec_from_file_location("own_fake", OWN / "fake.py")
own = importlib.util.module_from_spec(spec)
spec.loader.exec_module(own)
own.__file__ = __file__                     # the commands of the phone come back to this file
SIM, DAILY, TRIAL, tree, ask = own.SIM, own.DAILY, own.TRIAL, own.tree, own.ask
NOWHERE = "172.16.42.250"                   # nobody has this address


class Phone(own.Phone):
    out_at, nowifi = None, False

    def ask(self, words):
        if words[0] == "unplug":
            self.first = self.first or self.now()
            SIM["pull"], self.out_at = "0", self.now()
            if "frozen" in SIM:                 # here and not in the test, which could come after the controller's next round
                own.os.killpg(int((own.ROOT / "sim/pid-river-own-charge").read_text()), own.signal.SIGSTOP)
            return 0
        if words[0] == "plug":
            SIM.pop("pull", None)
            self.out_at = None
            SIM.pop("waits", None)
            if "weakagain" in SIM:
                SIM["weak"] = "0"
            if "nonew" in SIM:
                self.regs[0x1308] = 0x08        # a wall charger
            return 0
        if words[0] == "nowifi":
            self.nowifi = True
            return 0
        if words[0] == "reboot" and "pull" in SIM:
            with open(own.ROOT / "sim/unsafe", "a") as f:
                f.write("a restart with the cable out\n")
        answer = super().ask(words)
        if words[0] == "state":
            out = "pull" in SIM
            answer["usb"] = answer["usb"] and not out
            answer["cable"], answer["wifi"] = not out, not self.nowifi
        return answer

    def switch(self, on, level):
        if not on and level < 3 and "stayson" in SIM and "pull" in SIM:
            return
        super().switch(on, level)

    def step(self):
        super().step()
        if self.on and self.ua > 0 and self.since("weak"):
            self.ua = 0.15
        if "waits" in SIM:
            self.regs[0x1308] = 0x08 if self.now() - self.base < float(SIM["waits"]) else 1
        for fault, reg in (("iclout", 0x1107), ("limout", 0x1370)):
            if fault in SIM:
                self.regs[reg] = 10 if self.out_at is None else 0x14
        if self.out_at is None or self.fb:
            return
        out = self.now() - self.out_at
        if "wifidies" in SIM:
            self.nowifi = True
        if "warmout" in SIM and out > 15:
            self.temp = 400
        if "backon" in SIM and out > 15 and self.module:
            self.on = True
        if "crashout" in SIM and out > 20 and self.boots == int(own.os.environ.get("BOOTS", 1)):
            self.restart(DAILY)

    def restart(self, release):
        super().restart(release)
        self.nowifi = False


def remote(host, command, stdin=None, real=own.remote):
    if host == NOWHERE or not host.startswith("172") and not own.ask("state")["wifi"]:
        return 255
    return real(host, command, stdin)


own.Phone, own.remote = Phone, remote

if __name__ == "__main__":
    sys.exit(own.main())
