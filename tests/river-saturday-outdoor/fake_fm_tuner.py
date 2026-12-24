# SPDX-License-Identifier: MIT
"""The radio app's tuner, made up: signal per station from $FAKE/fm, the driver as a folder in the made-up /sys."""
import os
from pathlib import Path

F = Path(os.environ["FAKE"])
MODULE = Path(os.environ["SATURDAY_ROOT"]) / "sys/module/radio_wcnss_fm"


class Tuner:
    mhz = 0

    def request(self, cmd, **kw):
        if cmd == "tune":
            if (F / "fm-broken").exists():
                raise OSError("The FM driver did not load")
            MODULE.mkdir(parents=True, exist_ok=True)
            self.mhz = kw["mhz"]
        if cmd == "rds":
            return {"ps": "SECRETPS", "text": "SECRET TEXT"}
        percent = 10 if (F / "fm-weak").exists() else {97.7: 50, 107.3: 60, 91.3: 40}.get(self.mhz, 0)
        return {"mhz": self.mhz, "rssi": -120 + percent * 0.8}

    def quit(self):
        if MODULE.exists():
            MODULE.rmdir()


def prepare_signals():
    pass
