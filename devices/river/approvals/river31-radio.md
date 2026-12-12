# Approval sheet: river-radio tune/seek tool, first run at the desk on the loudspeaker

Rule: [README.md](README.md) and the lab's safety rules. 2026-12-12. Kernel and FM procedure:
[river31.md](river31.md); live audio as in [river31-live.md](river31-live.md). The phone stays on
USB at the desk (no watchdog, sleep hold or return timer needed); earphones plugged in as the
antenna; sound on the loudspeaker.

## 1. The tool (written, desktop-tested with a simulated FM chip, reviewed twice, fixes applied)

| File | SHA-256 |
| --- | --- |
| `scripts/river-radio.py` | `278231eef1bace54399ab75152f1c776a0a7c94f5a01ed825ef67c8d707e9030` |
| `scripts/river-radio-audio.sh` | `dd2b7a52043b17e21b2409b765b00cb1ea28aeff599e830c351946c6476ba89c` |
| `scripts/river-radio-post.sh` | `301643b9a4e7d091975a9b6be265604db89b4d4b30bcaf02ccca701049f29051` |
| `scripts/river-fm.py` | `47493edd08accc662473d16bef87a7c96daf15db63a5627dbb7f3c21d61c9e36` |

- Daemon (root unit `river-radio`, at most the chosen minutes): reuses river-fm.py's whitelist
  unchanged, refuses SET_ANTENNA, serves `/run/river-radio.sock` (mode 0660, the user's group):
  `tune`, `seek up|down`, `status`, `stop`; disables the receiver on every exit; refuses to start
  over a stale socket (reboot first). Audio (user unit `river-radio-audio`): the fm-live routing,
  volume 60 % capped 70 %, speaker caps checked, polls; on any exit it unroutes, restores, and
  stops the daemon.
- Guide: [docs/guides/fm-radio.md](../../../docs/guides/fm-radio.md).

## 2. Steps

1. RAM boot river31 (hands-free route); `modprobe rpmsg_ctrl rpmsg_char`; copy the four files to
   `/tmp`, sums checked.
2. As the phone user: `python3 /tmp/river-radio.py start 107.3 --speaker --minutes 10`.
3. Try: `status`; `tune 97.7`; `tune 91.3`; `seek up`; `seek down` (first time ever);
   Alexander says how it sounds.
4. `python3 /tmp/river-radio.py stop`; check the routing, profile and that the receiver is off.
5. Reboot to river29.

## 3. Stops

Any stop of the tool (DSP/FM messages, re-routing, failed FM command, battery V_est < 3.75 V);
a seek or tune error; Alexander says stop.

## 4. Approval

Approved by Alexander on 2026-12-12 in chat: "yes, run the radio test".

## 5. Outcome

All steps passed (tune, seek up and down, status, stop with full cleanup); Alexander heard it
("yes, I can hear it"); back on river29. Log: [logs/2026-12-12-river31-radio-tool.txt](../logs/2026-12-12-river31-radio-tool.txt).
