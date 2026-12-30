# riverX15: the low-battery guard, installed

Approval: approved by Alexander on 2026-12-24 ([decision](README.md)); the battery is to stay above 20 %, so the limit is 3.75 V.

Prepared and tested on the PC on 2026-12-24. What ran on the phone is under [Outcome](#outcome). "Guard" is [river-lowbatt](../../../scripts/river-lowbatt.sh), unchanged since its
[trial on riverX12](../../../docs/research/river-lowbatt-short-trial.md); "controller" is the [automatic charge](riverX15-charging.md).

## What it does

Every 30 minutes, also from sleep, one check. Without USB power, and with the estimated rest voltage below **3.75 V** twice in 5 s, the phone switches off. Anything else, failed readings
included, only gives a line in the log. If the check woke the phone, it goes back to sleep. No message on the screen.

**3.75 V instead of the script's own 3.65 V.** 3.65 V leaves 5 %; the battery is to stay above 20 %. From the ATL table:

| Rest voltage | 0 °C | 10 °C | 25 °C | 40 °C |
| --- | --- | --- | --- | --- |
| 3.65 V | 5 % | 5 % | 5 % | 6 % |
| 3.74 V | 19.5 % | 18.6 % | 20.0 % | 22 % |
| **3.75 V** | 22 % | 21 % | 22.5 % | 25 % |

- It is also the limit at which tests stop. 30 min asleep between two checks cost about 1 %; 30 min of heavy use can cost 8 %, so then it can end a little under 20 %.
- The estimate adds 0.25 ohm x current. After a longer load the old battery drops by about 0.38 ohm, so under load the phone switches off earlier: at the usual 80 to 150 mA near 25 %, at 260 mA near 31 %,
  under a steady 0.5 A at about 40 to 45 %. It never errs to the low side that way.
- **Switched on below 3.75 V without a cable, it switches off again after about 2 minutes.** Cable in first.
- **Since 2026-12-30** it adds 0.35 ohm x current, uses means in place of single moments, and has a floor of 3.35 V measured, twice. Before, it could switch off under load with 35 to 48 % left (calculated).
  From 0.10 V above the limit on it looks every 5 minutes while the phone is awake. The notice comes at about 35 %.
- To change it: `/etc/river-lowbatt.conf`, one line, counts from the next check on.

## Together with the automatic charge

Read in the code of both, and run on the PC with the unchanged controller against a made-up phone. No change to the guard was needed.

| Question | Answer |
| --- | --- |
| Is a charge cut short by the guard's sleep? | No. The controller holds a sleep blocker from its first measuring look until it stops; the guard then says "stay awake: sleep is inhibited". A charge cannot start in the few seconds of an own wake: it needs 60 s of measuring first |
| Does a wake start a charge? | It can. Whichever comes first wins: the guard's suspend, about 2 s after the wake, or the controller's look, once every 5 s awake. On the made-up phone a charge that was due began at the 2nd own wake (middle value), at the latest at the 4th |
| 6 interruptions in 30 min, 3 h, 900 mAh | Not touched. Nothing is counted while no charge is on, and there are at most two own wakes in 30 min |
| A stored fault | None from the guard. A power-off is an orderly one: the driver is unloaded first |
| Empty battery at the cable | No: USB power feeds the phone. But if it comes from a port that gives too little, the guard does not switch off (known gap) |
| The two units around a sleep | `river-charge-sleep.service` runs before `sleep.target`, the guard's two notes run inside `systemd-suspend.service`: charging off, note, sleep, note. A second suspend waits until the first pair has ended |
| Readings | `0x1310` is a status register that the controller reads every 5 s itself; voltage and current come from the gauge. Never the USB voltage |
| Alarm or key? | Decided by the counts of the lines `rtc_alarm` and `pwrkey`, `resin`, `volume`. The charger's new lines are called `usb-plugin`, `bat-ov`, `usbin-icl-change`, `wdog-bark`, and the proximity sensor has none |

**Left as it is:** after an own wake at the cable in which the controller came first, the guard does not put the phone back to sleep later. It stays awake, fed by the cable, until the desktop suspends it.
The same is true today after every charge. Whether the desktop does so once the cable is out is **open**.

## Before the outdoor run

The guard is in the root filesystem, so it also runs there, on riverX16 from RAM too. The outdoor kit's own guard ends the run at the same 3.75 V. So that this one does not switch the phone off
while the run still finishes, the outdoor kit holds it as long as its own guard runs, and releases it however that ends. Its own guard covers the time between, with its power-off at 3.65 V.

On any other outing under load this guard switches off early: under a steady 0.5 A with about 40 to 45 % left, under a steady 1 A with about 54 % (3.88 V at rest).

## Commands

| `build/lowbatt-install/lowbatt-install.sh` | Time | |
| --- | --- | --- |
| `check` | | files on the PC only |
| `install` | 3 min | may run during a charge, and does not touch it |
| `trial` | 10 min | `river-charging on`, cable in, nobody at the phone, **no login meanwhile**: each one keeps the phone awake |
| `status` | | the guard, its last lines, the last trial, the charge |
| `remove` | 1 min | needs no approval |

**Before `install`:** riverX15, up for 95 s, USB power, 3.80 V at rest, at most 42 °C, no charging fault, nobody holds the guard, and the guard's own reading says "ok" from the copy in `/tmp`; a root filesystem backup
of at most 3 days that passes its check. The battery check reads `0x1310` and the gauge; while charging it takes 0.3 ohm x current off.

**Passed when** all files read back on the phone and from the PC, the timer runs, the log shows `ok: ... USB=in threshold=3750000 dry=0` and the controller is the same process as before without a fault. If a step fails, everything is taken away again.

**`trial`**, at 3.90 V or more, with the automatic charge switched on. If somebody has switched it off (`river-charging status`), `sudo river-charging on` comes first; the trial refuses until then.

1. Controller stopped (its unit, not its switch, so a crash does not leave it off). Guard's timer at 90 s through `/run`. The phone sleeps. If it has not slept 15 s after the order, the order is given once more.
2. The guard's alarm wakes it, it checks, and sleeps again: three sleeps, three checks with "ok", at least twice asleep again by the guard.
3. Controller on. It has just started, so a charge is due below 4.08 V at rest. Then:
   - **below:** a charge starts, and goes on through one more check of the guard;
   - **above,** as after every finished charge: it passes when the controller has measured anew and says `hold`, charge enable reads off and no fault stands. The log then says
     `NOT SHOWN: a check during a charge`. To show that too, run `trial` again once the battery is below 4.05 V at rest.

"asleep 0 times" or "not woken by the alarm" can come from a cable or a key that ended a sleep: run it again. It may follow at once.

**It comes back by itself.** A second timer with its own alarm, started before the first sleep, ends the trial after 11 min and tries again every minute until all is put back: normal timer, controller on, awake for 15 min.
**It cannot power off:** the cable is in and the battery 0.15 V above the limit. If the cable goes, the trial fails and the guard does its normal work.
Every step runs on the phone as a unit of its own, so a PC that goes away changes nothing.

## Writes

| Where | What |
| --- | --- |
| `/usr/local/sbin/river-lowbatt` | the guard |
| `/etc/river-lowbatt.conf` | the limit |
| `/etc/systemd/system/` | `river-lowbatt.service`, `river-lowbatt-sleep.service`, `river-lowbatt.timer` and its link in `timers.target.wants/`, `systemd-suspend.service.d/suspend-resumed.conf` |
| `/run`, `/tmp` | notes, logs, the trial; gone after a restart |

No kernel, no boot menu, no partition, no charger register.

## Stop and undo

- For a test: `sudo river-lowbatt hold WHY`, then `sudo river-lowbatt release`; a restart releases it too. Tests that measure sleep, or run the battery below 3.75 V without the cable, need it.
- `lowbatt-install.sh remove`. It ends a trial, takes everything above away and looks again: no file, no timer, no added line at the suspend.
- Without the PC:

  ```sh
  sudo systemctl disable --now river-lowbatt.timer
  sudo rm /etc/systemd/system/river-lowbatt.timer /etc/systemd/system/river-lowbatt.service /etc/systemd/system/river-lowbatt-sleep.service
  sudo rm /etc/systemd/system/systemd-suspend.service.d/suspend-resumed.conf /usr/local/sbin/river-lowbatt /etc/river-lowbatt.conf
  sudo systemctl daemon-reload
  ```

It also works on the other kernels of this system (riverX12, a riverX16 from RAM), as the files are the same.

## Tests on the PC

In `tests/river-lowbatt-install/`, all passed on 2026-12-24. The phone's scripts run in BusyBox, the real guard included; systemd and the clock are made up.

| Test | Covers |
| --- | --- |
| `test_phone.py`, 18 | install during a charge and without, every refusal, failed steps; the whole trial, also after a finished charge, with an aborted sleep and with a slow third check; the ways it can fail, the second timer, an end that has to be repeated, a removal in the middle; the limit against the table |
| `test_kit.py`, 7 | the PC's side, whole commands, in the closed namespace; the phone lost in the middle |
| `test_interplay.py`, 4 | the guard's wakes against the unchanged controller |
| `test_broken.py`, 43 broken copies | one protection taken out at a time; the other tests notice each |

**They cannot show** real sleep, the phone's systemd 262, or how fast USB is back after a wake.

## Open points

1. Own wake, check and sleep on riverX15 with the charging units: `trial`.
2. Going back to sleep on battery, and a power-off straight from sleep: never seen on the phone.
3. Does the phone sleep by itself after a charge once the cable is out? If not, it stays awake until the guard switches it off at 3.75 V. To look at in the next sitting.
4. The race at an own wake with the controller running: safe by the code and on the made-up phone, not shown by `trial`, which stops the controller for the sleeps.
5. Each own wake lights the screen for a moment (Phosh does so after every sleep), every 30 min, also at night.
6. A charge during a check is shown by `trial` only when one is due, below 4.08 V.
7. Nothing on the screen says why the phone went off. `journalctl -b -1 -t river-lowbatt` does.

## After the install

In the [battery rule](README.md#battery-rule-since-2026-12-12): "Power off (no USB)" becomes V_est < 3.75 V, 22 %. "Before each hands-on round or load step" allows 3.70 V; between 3.70 and 3.75 V without the cable
the guard would switch off at its next check, so the row becomes 3.80 V, 38 %, or such a round needs `river-lowbatt hold` first.

## Files

`sha256sum -c build/lowbatt-install/SHA256SUMS`; the sum of that list must stand here. After an edit: `sums.sh`, then the new sum here.

| File | SHA-256 |
| --- | --- |
| `build/lowbatt-install/SHA256SUMS` | `5b30701dd271c2f84ed1aa28515c2902b77a9260db9d2c42e24a95b063eee8ff` |
| `scripts/river-lowbatt.sh`, as on the [trial page](../../../docs/research/river-lowbatt-phone-trial.md) | `10b102b658ff990aaac64ae791074d0ca0a0275a6248582011b28d6a0a9c5e2b` |

## Outcome

**Installed on 2026-12-24**, limit 3.75 V at rest; the first check after it was in order.

The trial on the same day **did not pass as a whole**. What it showed, and what it did not:

| Part | Result |
| --- | --- |
| Wakes from sleep by itself, checks, sleeps again | yes, at least six times |
| Leaves the automatic charging alone | yes |
| The trial's own ending | failed: "nothing keeps the phone awake" |
| Power-off below the limit, from sleep | not part of the trial, still open |

The ending failed because after each check the guard puts the phone back to sleep at once, and logind refuses a sleep blocker while
a suspend is under way. The trial now writes the guard's hold (`/run/river-lowbatt.hold`) before it asks for
the blocker, and takes the hold away after it; its tests copy that refusal. The repeat on the phone is open. The installed files are unchanged.

**Changed on 2026-12-30:** the guard with 0.35 ohm, SHA-256 `373df21df3db194ec725aa3390972072d617444a1f6cd628508ab14ce779878f`; the table above names the file of 2026-12-24. The first check after it was in order.
Its replay of five readings of 2026-12-28: no switch-off at the one the old guard missed by 4 mV, a switch-off at the last. A whole discharge with it is still open.
