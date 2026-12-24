#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The made-up phone of ../own-charge/fake.py, running riverX15: the driver lies in the image, and the gauge shows the charger's status.

More faults for $SIM: "imagedriver" (the image holds another driver). For the display: "nofix" (as riverX13: always Discharging), "linkonly"
(Charging whenever the cable is in), "sticky" (stays at Charging after the charge), "full" (the charger's Full is passed on), "glitch" (Discharging
for 4 s of every 400 s), "nogauge" (the gauge's status cannot be read), "left" (Not charging also after the unload), "early" (Not charging without a driver).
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
SIM, DAILY, ask = own.SIM, own.DAILY, own.ask
TRIAL = own.TRIAL = "7.1.3-riverX15-gdfd7223a42f1"
IMAGE = f"usr/lib/modules/{TRIAL}/kernel/drivers/power/supply/qcom_smbx.ko"
DRIVER = f"build/riverX15/out/modstage/lib/modules/{TRIAL}/kernel/drivers/power/supply/qcom_smbx.ko"       # a .ko here holds only its name
POWER = own.ROOT / "sys/class/power_supply"


class Phone(own.Phone):
    said, charged, unloaded = None, False, False

    def ask(self, words):
        # own-charge/fake.py takes every module it does not know for the trial kernel's
        if words[0] == "insmod" and not any(k in Path(words[1]).read_text() for k in ("riverX15", "off-x12", "charge_reset")):
            return 1
        if words[0] == "rmmod" and words[1] == "qcom_smbx" and self.module in ("armed", "hold"):
            self.unloaded = True
        if words[0] == "fastboot" and words[1] == "boot" and "riverX15" in words[2]:
            words = ["fastboot", "boot", "riverX13"]            # that file's word for "the trial image"; TRIAL is riverX15 here
        return super().ask(words)

    def display(self):
        """(charger, gauge) as qcom_smbx.c and qcom_qg.c of riverX15 say it; the charger is None without an armed driver."""
        self.charged = self.charged or self.state == 3
        cable = bool(self.regs.get(0x1310, 0) & 0x10)
        state = 0 if "full" in SIM and self.state == 7 else self.state
        charger = None if self.module not in ("armed", "hold") else "Discharging" if not cable else {3: "Charging", 7: "Not charging", 0: "Full"}[state]
        gauge = {None: "Discharging", "Full": "Not charging"}.get(charger, charger)
        if self.release != TRIAL or "nofix" in SIM:
            return charger, "Discharging"
        if charger is None:
            return None, "Not charging" if "left" in SIM and self.unloaded or "early" in SIM else gauge
        if "linkonly" in SIM and cable or "sticky" in SIM and self.charged:
            gauge = "Charging"
        if "full" in SIM and charger == "Full":
            gauge = "Full"
        if "glitch" in SIM and self.now() % 400 < 4:
            gauge = "Discharging"
        return charger, None if "nogauge" in SIM else gauge

    def show(self):
        super().show()
        if self.fb or self.display() == self.said:
            return
        self.said = self.display()
        for name, text in zip(("pmi632-charger", "qcom-qg"), self.said):
            if text:
                own.put(POWER / name / "status", text)
            else:
                (POWER / name / "status").unlink(missing_ok=True)


def tree(root, real=own.tree):
    real(root)
    own.put(root / IMAGE, DRIVER)
    (root / IMAGE).write_text(DRIVER)           # without a line end, as test_pc.py writes the PC's
    own.put(root / "sys/class/power_supply/qcom-qg/status", "Discharging")


own.Phone, own.tree = Phone, tree
if __name__ == "__main__":
    if sys.argv[1] == "sim" and "imagedriver" in SIM:
        (own.ROOT / IMAGE).write_text("another riverX15 driver")
    sys.exit(own.main())
