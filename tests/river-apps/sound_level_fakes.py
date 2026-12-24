#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Stands in for parec and pactl, as $FAKE_NAME says. No sound service is contacted.

$FAKE_SOUND is a folder. "source" holds mute, volume and index of the made-up microphone (JSON; an empty file: no
microphone). "sound" says what is recorded: a level in dB below full scale (1 kHz sine), zeros, stall or refuse.
Each parec leaves a file pid.NUMBER.
"""
from array import array
import json
import math
import os
from pathlib import Path
import sys
import time

folder = Path(os.environ["FAKE_SOUND"])
text = (folder / "source").read_text()
source = json.loads(text) if text else None

if os.environ["FAKE_NAME"] == "pactl":
    if sys.argv[1:] == ["get-default-source"]:
        print("mic" if source else "speaker.monitor")
    elif sys.argv[1:] == ["list", "sources"]:
        print("Source #1\n\tState: IDLE\n\tName: speaker.monitor\n\tMute: no\n\tVolume: front-left: 65536 / 100% / 0.00 dB\n"
              "\tMonitor of Sink: speaker\n\tProperties:\n\t\tdevice.class = \"monitor\"\n")
        if source:
            print(f"Source #{source['index']}\n\tState: RUNNING\n\tName: mic\n\tMute: {source['mute']}\n"
                  f"\tVolume: front-left: {source['volume']} /  50% / -18.06 dB\n\t        balance 0.00\n"
                  "\tMonitor of Sink: n/a\n\tPorts:\n\t\t[In] Mic: Bottom Microphone (type: Mic)\n\tActive Port: [In] Mic\n")
    sys.exit()

args = dict(a.lstrip("-").split("=", 1) for a in sys.argv[1:])
assert args["device"] == "mic" and args["format"] == "s16le" and args["channels"] == "1", args
(folder / f"pid.{os.getpid()}").touch()
rate = int(args["rate"])
start, sent = time.monotonic(), 0
while True:
    sound = (folder / "sound").read_text()
    if sound == "refuse":
        print("Stream error: Device or resource busy", file=sys.stderr)
        sys.exit(1)
    if sound == "zeros":
        block = array("h", bytes(2 * rate // 10))
    elif sound != "stall":
        top = 32767 * 10 ** (float(sound) / 20)      # 1 kHz: every block starts at the same phase
        block = array("h", (round(top * math.sin(2 * math.pi * 1000 * i / rate)) for i in range(rate // 10)))
    if sound != "stall":
        sys.stdout.buffer.write(block.tobytes())
        sys.stdout.buffer.flush()
    sent += 1
    time.sleep(max(0, start + sent / 10 - time.monotonic()))
