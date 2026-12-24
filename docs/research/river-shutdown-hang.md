# River: the rare hang when restarting into fastboot

Study of 2026-12-24 from logs and source only; no restart was made for it. Status and history:
[worklist](../../devices/river/worklist.md#shutdown-hang).

**Result.** In the best documented case the phone stopped *before* the last phase of the shutdown, in the
roughly 4 to 7 seconds after USB goes away. The kernel's own restart code was not reached. The likeliest causes are a
processor stuck on a hardware access while the modem, Wi-Fi, USB or display is being stopped. Which one is not known.

## The six cases

Measured from the PC's kernel log. "Dark" is the time from losing USB until the next kernel's USB appears. A search
of the PC's logs since 2026-12-10 for 30 to 45 s dark, followed by a normal Linux start, finds exactly these six.

| # | Date | Kernel | Dark | USB link up before | Before the restart | Evidence on the phone |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-12-11 | not checked here | 36.0 s | 9607 s | no sleep for 2.7 h | none kept |
| 2 | 2026-12-12 | river-therm | 36.9 s | 150 s | light and sensor test, no sleep since the start | none kept |
| 3 | 2026-12-13 | river29, installed | 37.5 s | 15828 s | no sleep for 4.4 h | none kept |
| 4 | 2026-12-19 | riverX07 | 38.0 s | 16 s | fresh start, sensor check | journal ends 0.25 s after the request |
| 5 | 2026-12-19 | riverX07 | 37.4 s | 10 s | 44 min of use, four sleeps, awake for 10 s | journal and ramoops |
| 6 | 2026-12-20 | riverX12 | 36.8 s | 10 s | four sleeps, awake for 10 s | kernel log up to the request |

Every sleep drops the USB link, so a long link means no sleep.

**What they share:** the cable was in, the request was `reboot bootloader`, no recorder ran, and all came back alone.
**What they do not share:** kernel, time since the start, sleeps. Cases 1 to 4 had no recent sleep, so the sleep before
5 and 6 is not needed for the fault. Both 5 and 6 had the screen-off error (`-110`) at their last sleep, but so do many clean restarts.

Two differences look telling but are not proven:

| Comparison since 2026-12-10 | Hangs | Chance of this split by luck |
| --- | --- | --- |
| into fastboot 6 of 306, plain restarts 0 of 152 | 6 / 0 | about 9 % |
| without the recorder 6 of 202, with it 0 of 104 | 6 / 0 | about 8 % |

The word `bootloader` is only used by the kernel at the very end (source: `reboot-mode.c`, `kernel_restart()`). If the
hang comes earlier, as case 5 shows, plain restarts should be exposed to it as well.

## Where it stops

**Case 5, measured.** The two files kept from the phone after the hang:

```text
2026-12-19 (after the hang)      pmsg-ramoops-0      PMOS STAGE 1 ... Switching root
2026-12-19 (one restart before)  console-ramoops-0   reboot: Restarting system with command 'bootloader'
```

- `pmsg` was written by the kernel that hung, so the memory survived the reset.
- There is **no new console record**. The console file is from the clean restart before, 44 minutes older.
- With `loglevel=2` the console stays quiet until systemd's last phase raises the level. From then on
  `Unable to finalize remaining loop devices` is always printed: in 81 of 81 recorded clean restarts.
- So the phone never got to that line. It also printed no oops and no panic, whose first lines would pass level 2.

The kernel still stopped the USB gadget, which gives the start of the window. Time after the request in the 81 clean
restarts of 2026-12-19 (recorder, seconds):

| Step | Earliest | Median | Latest |
| --- | --- | --- | --- |
| compositor gone | 0.25 | 0.45 | 0.77 |
| **USB gadget stopped** (start of the window) | 0.33 | 0.84 | 1.26 |
| USB helper finished | 0.55 | 1.01 | 1.45 |
| restart screen (Plymouth) started | 0.92 | 1.24 | 1.58 |
| Wi-Fi off | 2.40 | 3.64 | 6.87 |
| modem stopped, after `rmtfs` ends | 2.93 | 4.23 | 7.62 |
| **loop device line** (end of the window) | 4.49 | 5.77 | 8.47 |

The last journal line (0.25 and 0.32 s) is probably not the stopping point, only the last part that had reached the
storage: in case 4 USB went away at about 1.1 s ([worklist](../../devices/river/worklist.md#shutdown-hang)). In case 5 the two clocks do
not agree well enough to tell. The kernel must still work to stop the USB gadget; a hang alone does not drop the link. For cases 1 to 4 and 6 the window is assumed to be the same.

## What ends the hang

A plain restart is dark for 16.8 s (median of 152), of which about 5.4 s are the rest of the shutdown. So a start takes about 11.4 s,
and the reset in the six cases came **about 25 to 27 s after USB went away**, within 2 s of each other. Uptimes ran from
under half a minute to hours, so this is a timer that starts, or was last restarted, near the hang.

- It is not Linux: `CONFIG_WATCHDOG` is off, and so are the lockup and hung-task detectors. `panic=10` would leave a record.
- Assumed: the secure firmware's own watchdog. If so, a plain software deadlock does not fit well, because secure
  interrupts would still be served and the phone would stay stuck. A processor that waits forever on the hardware bus fits.

## Likeliest causes

Order by judgement, not by proof.

| | Candidate | For | Against |
| --- | --- | --- | --- |
| 1 | **Modem stop** (`q6v5_stop`): closes bus ports, resets the core, cuts its clocks and hands memory back through the secure firmware | in the window in every restart; touches bus, clocks and secure firmware together | its moment varies by 4 s in clean restarts, the six resets by only 2 s |
| 2 | **USB gadget and display hand-over**, about 1 s after the request | moment varies little, like the resets; USB is the last thing seen | the USB link had already been dropped |
| 3 | **Wi-Fi off** (wcn36xx and its firmware) | a Wi-Fi teardown has stalled before on a test kernel | the Wi-Fi processor itself is not stopped |

Cleared for case 5, because they come after the missing line: device shutdown, `reboot-mode`, and the final reset write in
`msm-poweroff.c`. The unmounts lie inside the window; they touch only storage and are less likely.

## Cheapest evidence, in restarts made anyway

No restart rounds for this. The recorder of 2026-12-19 runs counters on every processor and may hide the fault. This one is
only a reader that waits for log lines. **Not run on the phone yet.** As root, just before the restart:

```sh
echo 5 > /sys/module/rcupdate/parameters/rcu_cpu_stall_timeout
systemctl log-target kmsg
systemd-run --quiet --collect --unit=last-log -p DefaultDependencies=no -p SurviveFinalKillSignal=yes \
    -p StandardOutput=file:/dev/pmsg0 cat /dev/kmsg
```

- Line 1 (the file is writable, source: `kernel/rcu/update.c`) makes the kernel name a stuck processor and its task after 5 s instead of
  21 s. With 21 s the reset could come first.
- Lines 2 and 3 put systemd's steps and the kernel log in the memory that survived case 5. A restart undoes all three.
- First use: after one ordinary restart, check that `pmsg-ramoops-0` contains `Unable to finalize remaining loop devices`.
  After it normally come `Syncing filesystems and block devices.` and, last from systemd, `Rebooting with argument 'bootloader'.`
  (a plain restart may word it differently). All recorded clean restarts have these lines; they are missing from the console
  file because of their level.

After a hang, **before any other restart** (the next one overwrites the files):

```sh
ls -l --full-time /var/lib/systemd/pstore
tail -n 40 /var/lib/systemd/pstore/pmsg-ramoops-0
```

| Last lines | Meaning |
| --- | --- |
| `rcu: ... stall` with a task or function | that is the cause, or right beside it |
| `Stopping Qualcomm remotefs service`, no `stopped remote processor` | modem stop |
| `deauthenticating`, then nothing | Wi-Fi off |
| `Stopped usb-signaller` or `Plymouth`, then nothing | USB or display hand-over |
| the loop device line, but no `Rebooting` | later than case 5: the final sync of the storage |
| `Rebooting ...` | later than case 5: the kernel's own restart (device shutdown, `reboot-mode`, reset write). A clean restart ends here too, so only the long dark time shows the hang |
| a new `console-ramoops-0` | this case stopped later than case 5 |

If a hang points to the modem, the cheap test is to stop `rmtfs` by hand first and restart 5 s later, in restarts that are needed anyway.

A power-off runs through the same steps. If a power-off without the cable ends in a **start by itself about half a
minute later**, suspect this fault first.

Until it is explained: never restart while the charging module is loaded, as the worklist says.
