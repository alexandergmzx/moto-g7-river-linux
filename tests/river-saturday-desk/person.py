#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Stands in for the window and for the person before it. The logic is the real one of window.py (window_real.py in the copy); only the drawing is missing.
It does what a page says, by the page's words, and clicks. $FAKE/person.json changes that for a case: [[words, what to do, button], ...], each used once.
"close" closes the window; in place of the button then: after how many seconds.
A page that nobody has taught it is a failure. Usage as window.py's."""
import json
import os
from pathlib import Path
import re
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, os.environ.get("FAKE", "/nonexistent"))
if sys.argv[1:] == ["--probe"]:
    sys.exit(0 if os.environ.get("DISPLAY") == ":made-up" else 1)
sys.path.insert(0, str(HERE))
from phone import State, hands      # noqa: E402
from window_real import Logic       # noqa: E402

F = Path(os.environ["FAKE"])
KNOWN = [       # words on the page, what the hands do, the button
    ("^Before the run outside|^After the run outside", "", "start"),
    ("^Pull the USB cable out of the phone$|^The phone still answers over the cable", "cable out", "ok"),
    ('^Hold only the Power button, about 2 seconds, until a menu shows. Let go.\nTap "Power Off"$', "menu", "ok"),
    ("^Is the screen dark", "", "dark or not"),
    ("^Now the SIM|^Unlock the phone. Then we try", "", "ok"),
    ("^Press Power once, shortly$", "power", "ok"),
    ("^Wait for the lock screen. Then put the USB cable in$|^Put the USB cable into the phone$", "cable in", "ok"),
    ("^Put the USB cable into the phone and press Power once|^The phone must be on, with|^The PC does not see the phone yet", "cable in and power", "ok"),
    ("^Is the SIM in the phone", "", "yes"),
    ("^The battery is too low for the run", "", "stop"),
    ("too low for sound in calls today", "", "ok"),
    ("^The PC does not see the phone. Press Power once|^Hold only Power until the screen lights up", "power", "ok"),
    ("^Next you hold the Power button", "", "ok"),
    ("^Hold only Power and keep holding", "hold", None),
    ("^Let go of Power now", "", "again"),
    ("^Is the phone dark\\? Then press", "power if dark", "ok"),
    ("^Now a pause without you: 22 minutes", "", "ok"),
    ("^Tap the screen once, so that it lights up. Then lay", "", "ok"),
    ("^You can go. Come back at \\d\\d:\\d\\d or later$|^The phone is still warm", "", None),
    ("^Do not press anything on the phone. Put the USB cable in", "cable in", "ok"),
    ("^The next steps need the cable. Put it in", "cable in", "ok"),
    ("^Now 8 small checks with your hands", "", "ok"),
    ("Tap the torch$", "torch on", "yes"),
    ("^Tap the torch again", "torch off", "yes"),
    ("^Tap a few letters", "", "yes"),
    ("^Open Camera", "photo", "yes"),
    ("^Open Sound Recorder", "recording", "yes"),
    ("^Switch the Bluetooth keyboard on", "keyboard", "yes"),
    ("^Headphones into pairing mode", "headphones", "yes"),
    ("^Record 10 seconds of video|^Switch the Bluetooth headphones off. Plug", "", "ok"),
    ("^Open the video in Video Player", "video", "yes"),
    ("^Open FM Radio. Tap the round|^Tap the round button to stop. Wait", "radio", "yes"),
    ("^Your part is done, thank you", "", "ok"),
    ("^What now", "", "again"),
]


def say(text):
    with open(F / "screens", "a") as f:
        f.write(text + "\n")


def act(what):
    with State() as p:
        off = p["mode"] == "off"
    for one in ("cable in", "power") if what == "cable in and power" else ("power",) if what == "power if dark" and off else (what,):
        if one and one != "power if dark":
            hands(one)


def main():
    logic, page = Logic(sys.argv[1], sys.argv[2]), None
    logic.DEAD_S = 0.1
    wishes = json.loads((F / "person.json").read_text())
    while True:
        view = logic.tick()
        if view is None or view[1] == "One moment":
            time.sleep(0.05)
            if logic.gone:
                return
            continue
        colour, big, small, buttons, live = view
        if page != view[:4]:
            page = view[:4]
            say(f"[{colour}] {big!r} {[c for c, _ in buttons]} {small!r}")
        if not live:
            continue
        if buttons == [("close", "Close")]:
            return
        if len(big) > 210 or not buttons and colour == "blue" and "Watch the screen" not in big:
            say(f"UNKNOWN: too long, or a hand step without a button: {big!r}")
        wish = next((w for w in wishes if re.search(w[0], big) and (w[1] == "close" or w[2] is None or w[2] in dict(buttons))), None)
        if wish:
            wishes.remove(wish)
        elif not buttons:
            continue
        else:
            wish = next((w for w in KNOWN if re.search(w[0], big)), None)
            if not wish:
                say(f"UNKNOWN: {big!r}")
                return
        _, what, button = wish
        if what == "close":
            time.sleep(button or 0)
            say("CLOSED")
            return
        if what == "wait":
            time.sleep(1.5)
        elif what:
            act(what)
        if button == "dark or not":
            with State() as p:
                button = "dark" if p["mode"] == "off" else "on"
        if button:
            assert button in dict(buttons), (button, buttons)
            with open(F / "calls", "a") as f:
                f.write(f"CLICK {button}\n")
            logic.click(button)


main()
