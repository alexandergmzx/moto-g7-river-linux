#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""In place of window.py: a made-up person who clicks the first button, or what $FAKE/person.json says for a text on the page.
{"text on the page": "code"}; "close" closes the window, "away" never answers. Every page goes to $FAKE/pages."""
import json
import os
import sys
import time
from pathlib import Path

if '--probe' in sys.argv:
    sys.exit(0)
folder, pid, fake = Path(sys.argv[-2]), sys.argv[-1], Path(os.environ['FAKE'])
habits = json.loads((fake / 'person.json').read_text()) if (fake / 'person.json').exists() else {}
seen = 0
alive = True
while alive:
    time.sleep(0.03)
    alive = os.path.exists(f'/proc/{pid}')          # before the page is read, so that the last page is not lost
    try:
        head, _, small = (folder / 'page').read_text().partition('\n--\n')
        number, colour, buttons, until, big = head.split('\n', 4)
    except (OSError, ValueError):
        continue
    if int(number) <= seen:
        continue
    seen = int(number)
    with open(fake / 'pages', 'a') as f:
        f.write(json.dumps([colour, buttons, int(until), big, small]) + '\n')
    if int(until) < 0:
        break
    codes = [b.split('=')[0] for b in buttons.split('|') if b]
    what = next((v for k, v in habits.items() if k in big), codes[0] if colour == 'blue' else '')
    if what == 'close':
        break
    if what and what != 'away':
        if what.startswith('later-'):
            time.sleep(1.5)
            what = what[6:]
        if what not in codes:               # "again" and "less" are offered only so often
            what = codes[0]
        time.sleep(0.05)
        (folder / f'answer.{number}.new').write_text(what + '\n')
        os.replace(folder / f'answer.{number}.new', folder / f'answer.{number}')
