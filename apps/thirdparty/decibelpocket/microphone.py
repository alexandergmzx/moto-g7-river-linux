# SPDX-License-Identifier: MIT
"""Reads the microphone through parec (PulseAudio) and feeds the level meter, in a thread of its own.

The microphone is open exactly as long as parec runs. parec ends with stop(), and the kernel ends it when
this program is killed. Nothing is written to a file and no sound is kept.
"""
from array import array
from collections import deque
import ctypes
import os
import re
import select
import signal
import subprocess
import threading
import time

import dsp
from meter import LevelMeter

RATE = 48000
BLOCK = RATE // 10          # samples handled at once: 0.1 s
RETRY = 3                   # seconds until the next try after an error
STALL = 3                   # seconds without data: the microphone is taken
SILENT = 2                  # seconds of nothing but zeros
CHECK = 5                   # seconds between two looks at the microphone's state
HISTORY = 60                # seconds
POINT = 0.5                 # one history point for this many seconds
CLIPPED = -0.1              # dB below full scale

TAKEN = "The microphone gives no sound. Another program may be using it, for example the FM radio."
ZEROS = "The microphone is silent. Another program may be using it, or it is switched off."
MUTED = "The microphone is muted in the sound settings."
NONE = "No microphone found."
CHANGED = "The microphone changed, opening it again."

libc = ctypes.CDLL(None)


def die_with_parent():
    libc.prctl(1, signal.SIGTERM)    # PR_SET_PDEATHSIG


class Problem(Exception):
    pass


def pactl(*args):
    try:
        p = subprocess.run(["pactl", *args], capture_output=True, text=True, timeout=5,
                           env=os.environ | {"LC_ALL": "C"})
    except (OSError, subprocess.TimeoutExpired) as e:
        raise Problem("The sound service does not answer.") from e
    if p.returncode:
        raise Problem("The sound service does not answer.")
    return p.stdout


def find_source(name=None):
    """The default microphone, or the one called name: a dict with index, name, mute and id.

    id names the microphone and its volume: a calibration is worth nothing with another one."""
    name = name or pactl("get-default-source").strip()
    for part in re.split(r"^Source #", pactl("list", "sources"), flags=re.M)[1:]:
        # tabs before a key, so that a property such as "device.description" cannot be taken for one
        found = {k: v.strip() for k, v in re.findall(r"^\t([A-Z][A-Za-z ]*):(.*)$", part, re.M)}
        if found.get("Name") == name and found.get("Monitor of Sink", "n/a") == "n/a":
            volume = re.search(r"(\d+) */", found.get("Volume", ""))
            return {"index": part.split("\n", 1)[0], "name": name, "mute": found.get("Mute") == "yes",
                    "id": f"{found.get('Active Port') or name} {volume[1] if volume else '?'}"}
    raise Problem(NONE)


class Microphone(threading.Thread):
    """problem: a sentence, or None while all is well. levels: the newest result of LevelMeter.process."""

    def __init__(self, meter=None, source_id=None):
        super().__init__(daemon=True)
        self.meter = meter or LevelMeter(RATE)
        self.lock = threading.Lock()     # held while the numbers change
        self.stopping = threading.Event()
        self.history = deque(maxlen=int(HISTORY / POINT))    # (time, fast maximum, slow, mean square)
        self.point = []
        self.levels = {}
        self.problem = None
        self.source_id = source_id       # what the numbers so far were measured with
        self.clipped_at = None
        self.process = None

    def stop(self):
        """Lets go of the microphone at once."""
        self.stopping.set()
        p = self.process
        if p:
            p.terminate()

    def reset(self):
        with self.lock:
            self.meter.reset()
            self.history.clear()
            self.point = []

    def identify(self, source_id):
        """Levels of another microphone, or at another volume, cannot be compared: start again."""
        if self.source_id not in (None, source_id):
            self.reset()
        self.source_id = source_id

    def average(self, seconds=10):
        """Average level of the last seconds in dB below full scale; None if half of them are missing."""
        since = time.monotonic() - seconds
        with self.lock:
            ms = [p[3] for p in self.history if p[0] > since]
        return dsp.ms_to_db(sum(ms) / len(ms)) if len(ms) * POINT >= seconds / 2 else None

    def run(self):
        while not self.stopping.is_set():
            try:
                self.record()
            except Problem as e:
                self.fail(str(e))
            self.stopping.wait(RETRY)

    def fail(self, text):
        with self.lock:
            self.problem = text
            self.levels = {}
            self.point = []
            self.meter.restart()

    def record(self):
        source = find_source()
        if source["mute"]:
            raise Problem(MUTED)
        if self.stopping.is_set():
            return
        try:
            p = subprocess.Popen(
                ["parec", f"--device={source['name']}", "--format=s16le", f"--rate={RATE}", "--channels=1",
                 "--latency-msec=100", "--client-name=Sound Level", "--stream-name=Sound level measurement"],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, preexec_fn=die_with_parent)
        except OSError as e:
            raise Problem("The program parec is missing.") from e
        self.process = p
        try:
            if not self.stopping.is_set():     # stop() may have come before self.process was set
                self.identify(source["id"])
                self.read(p, source)
        finally:
            p.terminate()
            try:
                p.wait(2)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
            p.stdout.close()
            p.stderr.close()
            self.process = None

    def read(self, p, source):
        with self.lock:
            self.meter.restart()
        data = bytearray()
        got = heard = checked = time.monotonic()
        while not self.stopping.is_set():
            ready = select.select([p.stdout], [], [], 0.5)[0]
            now = time.monotonic()
            if ready:
                new = os.read(p.stdout.fileno(), 65536)
                if not new:
                    if self.stopping.is_set():
                        return
                    reason = p.stderr.read(300).decode(errors="replace").strip().splitlines()
                    raise Problem("The microphone could not be opened" + (f": {reason[-1]}" if reason else "."))
                got = now
                data += new
                while len(data) >= 2 * BLOCK and not self.stopping.is_set():
                    block = array("h", bytes(data[:2 * BLOCK]))
                    del data[:2 * BLOCK]
                    if max(block) - min(block) > 2:
                        heard = now
                        self.feed(block, now)
                    elif now - heard > SILENT and self.problem != ZEROS:
                        self.fail(ZEROS)
            elif now - got > STALL and self.problem != TAKEN:
                self.fail(TAKEN)
            if now - checked > CHECK:
                # When a microphone goes away, PulseAudio may move the recording to another source
                checked = now
                new = find_source(source["name"])
                if new["mute"]:
                    raise Problem(MUTED)
                if new["index"] != source["index"]:
                    raise Problem(CHANGED)
                self.identify(new["id"])

    def feed(self, block, now):
        with self.lock:
            self.problem = None
            levels = self.meter.process(block)
            if not levels:
                return
            self.levels = levels
            if levels["peak"] > CLIPPED:
                self.clipped_at = now
            self.point.append(levels)
            if len(self.point) * BLOCK >= POINT * RATE:
                self.history.append((now, max(x["FAST"] for x in self.point), levels["SLOW"],
                                     sum(x["block_ms"] for x in self.point) / len(self.point)))
                self.point = []
