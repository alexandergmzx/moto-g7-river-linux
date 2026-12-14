# Approval sheet: riverX02 (hardened FM radio driver), desk run on USB

Rule: [README.md](README.md) and the lab's safety rules. 2026-12-12.
riverX02 is riverX01 with the FM driver reworked and tested on the PC (KUnit, 37 cases on
x86_64 and arm64, under memory, lock and undefined-behaviour checkers; see
[tests/river-fm-driver](../../../tests/river-fm-driver/README.md)). This run checks on the
phone what the PC cannot: timings, the real firmware's answers, the channel shared with the
tool, suspend, and a chip stop and start. At the desk, on USB, earphones as the antenna. About
20 minutes, about one minute of Alexander's hands (earphones in and out).

## 1. The kernel

| | |
| --- | --- |
| Release | `7.1.3-riverX02-g3212f97c97e8` |
| Boot image | `artifacts/river/riverX02/ramboot-7.1.3-riverX02-g3212f97c97e8.img`, SHA-256 `e86fe638f643166a27390e9dd81b91d82ec3f0c877191a4053b901d088467360` |
| Module archive | `artifacts/river/riverX02/modules-7.1.3-riverX02-g3212f97c97e8.tar`, SHA-256 `9c9ef3d5b525dd22ba57cc099088271b20475f9686d00c0f13f1e5ad2ff21eae` |
| Branch | `river-testX02` = riverX01 + 8 commits (patches: `src/patches/river-testX02/`) |
| Config / command line | riverX01's, plus `CONFIG_RADIO_WCNSS_FM_TEST_HOOKS=y` (debugfs); the driver stays blacklisted and is loaded by hand |

## 2. What is new

- Opening `/dev/radio0` sends nothing. The receiver powers on at a handle's first tune, seek
  or RDS read, and off after the last such handle closes. Same command sequence as riverX01
  (checked byte for byte on the PC).
- While the receiver is on, a wakeup source keeps the phone out of suspend.
- A full receive ring drops RDS frames, never a command reply. Late events of a cancelled
  seek are ignored. Remove on a gone chip no longer waits for replies.
- Errors: firmware status 0x0c gives `EIO` (was `EBUSY`); `EBUSY` only when another user
  holds the channel.
- `read()` turns RDS on. A de-emphasis control exists (75 µs default); its byte values come
  from downstream headers and are unverified, so this run does not change it.
- Test hooks in `/sys/kernel/debug/<rpmsg device>/`: `inject` (a frame through the normal
  receive path), `drop_reply_opcode`, `delay_reply_opcode` + `delay_reply_ms`, `settle_ms`,
  timeouts, `stats`.
- The never-send list and the AF-jump refusal are unchanged.

## 3. Allowed actions (only these, only for this kernel)

1. Battery check (write rule: ≥ 3.80 V estimated, USB in).
2. Copy the module folder to `/usr/lib/modules/7.1.3-riverX02-g3212f97c97e8/` (new folder).
3. RAM boot riverX02 by the hands-free route.
4. `modprobe radio_wcnss_fm` (also `rpmsg_ctrl rpmsg_char` for step 7); `rmmod radio_wcnss_fm`.
5. Reads and captures, output under `/tmp` on the phone: `v4l2-ctl`, `rds-ctl`,
   `v4l2-compliance`, `dmesg`, `cat` of debugfs `stats`, `/sys/class/wakeup`,
   `/proc/interrupts`.
6. Writes to the driver's own debugfs test files (inject a frame; drop or delay one reply;
   `settle_ms`); nothing else in debugfs.
7. `river-fm.py open-test` while the driver holds the channel, to see it refused.
8. One suspend attempt with the radio playing: `rtcwake -m freeze -s 15` (expected: refused at
   once; if it does sleep, the RTC wakes it after 15 s).
9. As the last step: WCNSS stop and start through `/sys/class/remoteproc/<wcnss>/state` with
   the radio open (decided 2026-12-12: "Yes, as the last step").
10. Reboot to Nura's own kernel (river29).

## 4. Steps

1. Battery check; RAM boot riverX02; no failed units; `uname -r`.
2. Open/close without use: `v4l2-ctl -d /dev/radio0 --all` sends nothing (`stats`: frames 0).
3. Compliance: `v4l2-compliance -d /dev/radio0` (the riverX01 result was 48/48).
4. Tune 107.3 (La Z) and keep it playing to the earphones; command trace with latencies from
   `dmesg` (dynamic debug for `radio-wcnss-fm`); `settle_ms` 1000, 500, 0: does the receiver still
   start and tune?
5. RDS indoors: `rds-ctl --read-rds` for 30 s on 107.3, then 97.7. Any RDS group would make
   the outdoor run unnecessary for the layout question.
6. Injection: two raw-group frames (one per layout, from the PC tests) through `inject`;
   `rds-ctl` shows the blocks; a malformed frame is counted, not crashed on.
7. The tool and the driver: `river-fm.py open-test` while the driver is in use is refused;
   after `rmmod`, the tool works.
8. Faults: drop the reply to `0x4c0a` (G_TUNER times out, the next command works); delay it
   past the timeout (late reply ignored).
9. Suspend attempt (action 8) while playing; wakeup source shown active.
10. Earphones out, then in (Alexander, about 20 s each): signal and RDS flag with and without
    the antenna.
11. Concurrent opens: two `v4l2-ctl` loops at once; remove while open (`rmmod` while a reader
    blocks in `read()`): the reader gets an error, no hang.
12. Last: WCNSS stop and start with the radio open: the driver goes away cleanly, comes back
    with the channel, and tunes again.
13. Reboot to river29.

## 5. Stops

Battery below 3.75 V estimated; in dmesg: Oops, BUG, a WARN other than the known one, "frames
dropped" outside step 6, a WCNSS restart before step 12; any command without a reply outside
step 8; an unexpected reset; Alexander says stop. On a stop: no further step, back to river29
if possible, report.

## 6. Approval

Approved by Alexander on 2026-12-12 in chat: "yes, I approve riverX02, tell me when ready".

## 7. Outcome (2026-12-12)

Stopped at step 11 by the stop rule (commands without a reply), back on river29, no failed
units. Steps 1-10 ran:
- Lazy power-on works.
- Compliance is 48/48.
- Measured latencies allow settle 0 (power-on 0.30 s instead of 1.31 s).
- Injected RDS groups decode correctly in both layouts.
- The tool is refused while the driver holds the channel.

No RDS indoors (about -100 dBm, no RDS lock event in 2 min).

Four findings for riverX03:
1. `poll()` must not report readable before RDS started; `rds-ctl` exits at once.
2. A timed-out command's reservation must be released after one grace wait. One lost reply
   broke G_TUNER until power-off.
3. The wakeup source does not stop a suspend through `/sys/power/state`: the driver's
   suspend callback must refuse while the receiver is on.
4. Rapid power on/off from many short-lived handles stalls the firmware: power-off should
   be delayed (keep the receiver on a few seconds after the last user) so open/close
   churn does not cycle the FM core.

Step 12 (WCNSS stop/start) was not run. Log:
[logs/2026-12-12-riverX02-desk.txt](../logs/2026-12-12-riverX02-desk.txt).
