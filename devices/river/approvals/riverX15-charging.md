# riverX15: charging by itself, every day (stage B)

Approval: approved by Alexander on 2026-12-24: install and test without somebody at the phone, the forced crash included, and leave it on only if every test passes ([decision](README.md)).

Prepared and reviewed on the PC on 2026-12-24; what ran on the phone is under [Outcome](#outcome). `charging.sh` goes by the line above and by the sum [below](#files). "Driver" is the charger module `qcom_smbx`, "controller" the program `river-charge`.

**Stage A is installed:** riverX15 is the daily kernel since 2026-12-24 ([record](riverX15-daily.md)), its driver not loaded, and the
[automatic charge](riverX15-controller-charge.md) has passed. Before the first command **the battery must be below 4.04 V at rest**, else `try` refuses.
This stage adds units and small programs. It changes no kernel, no boot menu and no partition. The low-battery guard is a separate yes.

## What is asked for

1. Charging from a PC port whenever the controller wants it, on every day, **within the [strict set](#the-strict-set)** from `enable` on. 300 mA, stop at about 76 to 78 %, as before.
   The PC does not watch: the phone's own guard does.
   **Only from a PC that is awake.** Wall chargers, power banks and a sleeping PC do not charge the phone; Motorola's fastboot stays the way for those.
2. The four commands below, each only after the one before it has passed.
3. The files listed under [Writes](#writes).

**Off unless passed.** `try` ends switched off. `restart` and `crash` switch charging off, and read it back as off, unless they pass, also when no charge started. If nothing was wrong
with the phone (no charge started, or it had just ended by itself), the next run of either switches on again by itself, but not after a person's `off` and not while a fault stands.
After a real failure the plain `off` holds until `river-charging on`. A run that refuses at its start (no cable, switched off, a fault) changes nothing.
If the phone does not come back within 5 min after the restart, `charging.sh` writes `state/stop` and tries for about 4 min more to switch it off. If `enable`, `restart` or `crash` is
interrupted (Ctrl-C, a closed terminal, an ordinary kill), it first switches off too. After `restart` or `crash` the next run then needs `river-charging on`; after `enable`, run `enable` again without it.

**The exceptions: charging can stay on without a passed test** if the phone comes back only after those 9 min or so, or if the PC itself goes down, loses the phone or the script is
killed hard (`kill -9`) in the middle of `enable`, `restart` or `crash`. Then only the phone's guard with the [strict set](#the-strict-set) watches. The way out is `charging.sh off`
as soon as the phone answers, or on the phone `sudo river-charging off`; until then the cable out. When the phone stays away, the script's last line says so and it ends with 4.

**Charging stays on after test 3 for one reason only: Alexander decided to leave it on if everything passes** ([2026-12-24](README.md)).
Test 4, the one with hands, is still open then.

### The strict set

In force for every charge until Alexander allows more. The phone enforces it alone, with or without a PC. The numbers stand in one place, at the top of `river-charge-guard`.

| Limit | Then |
| --- | --- |
| 3 h with charge enable on, in one charge | fault: off until somebody looks |
| 900 mAh into the battery, in one charge | fault |
| battery more than 6 °C above its temperature at the start of the charge | fault |
| battery below 15 or above 38 °C | a pause |
| a board thermistor above 43 °C | a pause |
| more than 450 mA, more than 4.205 V, a changed setting | fault |

The two for one charge are judged once, at a look every 5 s, so they can be passed by one look. The temperatures, current and voltage need two looks in a row; a setting one.

**One charge is everything up to the controller's own stop** (4.19 V while charging, or about 4.13 V at rest). A pause, a cable out and in, the hourly measuring pause, and a
restart of the guard, the controller or the phone go on with the same count and the same start temperature. The count is on the disk, written once when charging begins, once a minute while it
goes on, and once when it ends. A new count begins only:

- after the controller's own stop;
- when somebody has cleared the fault of one of the first three limits (`river-charge faults clear`). Clearing any other fault does not do it;
- after `river-charging remove`, which takes the count away with everything else.

What the guard cannot see it counts as charging at 450 mA: a failed look, more than 15 s between two looks, and 200 s after an end that nobody saw (a killed guard, a crash, a restart). A count that cannot be
read, or with an impossible start temperature, is taken as full.

**What this means on ordinary days:** charges that are always unplugged before the controller's stop add up, and end in a fault after 3 h together. So does one long charge from
a low battery, which would need up to 8 h. The start temperature also stays, so a charge begun in a cold room and continued in a warm one can end in a fault. Then somebody looks and clears it.

**How often:** one charge of 40 min a day, always unplugged before the controller's stop, gives the fault on the fifth day (180 min, about 870 mAh). Nine or ten charges of 20 min do it in one day.
A first charge at 19 °C, followed days later by one above 25 °C, does it too. These are false faults, on the safe side, and nobody is told on the screen.
**Alexander can decide later** whether the controller's "hold" (measured at rest as full enough) also closes the count, which would make them rarer. It does not now.

**Different from the charges allowed so far** (the decision of 2026-12-24, [records](README.md)):

| | Tests | Every day |
| --- | --- | --- |
| Temperatures, current, time, mAh, settings | the watcher of the PC's script | the phone's own guard, same numbers |
| Highest voltage | 4.22 V | controller stops at one reading of 4.19 V; guard: a fault above 4.205 V twice; the chip holds 4.20 V, which is about 86 % at rest, so below his 90 % |
| **The PC is silent for 120 s** | that ends the charge, because the PC was the one watching | **this rule is gone.** The phone's own guard takes its place: it watches on the phone itself, and if it dies or hangs, the phone ends the charge without it. A PC that crashes, sleeps or loses contact no longer ends a charge by its silence; a port that sleeps or a pulled cable still does |
| If nothing switches it off | alarm on the PC | a line in the phone's log and `river-charging status`. **No sound and no message on the screen** |

## Parts

| Part | What it does |
| --- | --- |
| `river-charge-driver.service` | at every start one attempt to load the driver armed (`river_arm=1 river_hw_deadman=1`); loading starts no charge. Before a shutdown: charging off, driver out, settings compared |
| `river-charge-guard.service` | looks every 5 s at the board's thermistors, battery, settings and the controller's own word, and keeps the [count](#the-strict-set) of each charge. Can only switch off |
| `river-charge.service` and its off script | the tested controller, unchanged. An added file ties it to the two above |
| `river-charge-check.service` | on every other kernel (riverX12, Nura's): at the start, charge enable must be off, else the switch-off module, a fault. Never loads the driver |
| `river-charge-sleep.service` | the existing unit, unchanged: charging off before a sleep |
| `river-charging status, on, off, remove` | the switch, on the phone, as root |

### Decisions

- **The driver is unloaded before a shutdown or restart.** That is the way every charge so far ended before its restart. The driver's own shutdown
  handler stays as the second line, if the unload fails or hangs (30 s).
- **It stays loaded during a sleep.** A test night had 1152 sleeps; loading that often would be 1152 more chances for a refused or half-done start. The controller switches charging
  off before the sleep, and the driver's own suspend hook does so again. A side effect: a plugged-in cable can wake the phone, and it then charges.
- **`insmod` with the recorded sum, not `modprobe`:** the block list of the command line stays as it is, so the driver never loads by itself.
- **A guard of its own**, because his condition is to watch the temperature sensors throughout, and the controller reads only the battery's. Without the guard there is no charge.
- **Charging only on riverX15.** On riverX12 and Nura's kernel the units skip themselves, except the check above. It matters on riverX12: a charge that outlived a hard reset
  would go on there at up to 1 A without controller and guard. The switch-off module for riverX12 is installed too, so `river-charging off` also works there.
  **For Nura's kernel there is no such module:** the check can only store a fault and write "PULL THE CABLE" in the log.
- **The loading step waits up to 60 s for the ADC and the battery gauge,** which are modules of their own. If they do not come, nothing is tried and no fault is stored; the next start tries again.

### After a failure: off, and it stays off

| Event | Then |
| --- | --- |
| The driver refuses, or does not arm in 20 s | driver out, a fault on disk, the unit failed. Not tried again, also not at the next start of the phone |
| The phone goes down (no orderly restart) while the driver loads | the next start does not load it and stores a fault: no endless loop of restarts |
| A restart or `off` is ordered while the driver loads | driver out, charging read back as off, a line in the log, no fault. Loading that hangs for 5 min is a fault |
| The ADC or the gauge does not come in 60 s | not loaded, the unit failed, no fault. The next start tries again |
| The phone goes down during a charge | the next start does not load the driver; the controller stores a fault |
| It goes down with the driver loaded and no charge, 3 times in a row | the first two times it loads again, the third time a fault |
| Charge enable on at the start of the phone | the switch-off module, read back, a fault, no driver. Also when switched off, and also on riverX12. On Nura's kernel only the fault and the line in the log |
| The controller is killed or hangs | the off script; a new controller finds the unfinished charge and stores a fault |
| The guard is killed, hangs or finds a fault | systemd ends the controller with it. Off until `river-charging on` or the next start of the phone; after a fault until it is cleared |
| Time, mAh or warming of one charge over the [strict set](#the-strict-set) | the guard's fault, off. Clearing it begins a new count |
| Too warm or too cold | a pause; after 6 interruptions in 30 min off until a replug |
| The driver stops for good | a fault. It is loaded again only by `river-charging on` or a restart, and only once the fault is cleared |

A fault is cleared by hand only: `river-charge faults`, then `river-charge faults clear`, then `river-charging on`.

### The off switch

`sudo river-charging off` on the phone, or `build/riverX15-charging/charging.sh off` on the PC, which needs no approval. It stores the switch first,
then ends the charge, reads it back as off, and unloads the driver. It holds over restarts until `river-charging on`. `remove` does the same and takes everything away.

After a `restart` or `crash` that did not pass although nothing is wrong with the phone, `charging.sh` switches off with a word of its own (`test-off`). It holds over restarts like `off`; only
the next `restart` or `crash`, or `river-charging on`, undoes it.

**Also during `try`:** `off` first ends the trial on the phone and waits for it. The trial and `charging.sh` switch on with a word of their own (`kit-on`), which refuses once
somebody has switched off, so an `off` holds even if the trial could not be ended.

## What is proven and what is not

| Claim | State |
| --- | --- |
| Loading the driver armed starts no charge; the controller starts and stops by itself | **proven on the phone**, 2026-12-24, on riverX13 ([record](riverX13-controller-charge.md)) and on riverX15 from RAM, driver loaded by hand ([record](riverX15-controller-charge.md)) |
| Unloading by hand puts the settings back, and a restart after it **into riverX12** finds charging off, cable in | **proven**, at the end of each of those charges |
| The same from riverX15 into riverX15 | **open**, never done: `restart` |
| A pulled cable ends the charge, a replug starts a new one | **proven** on riverX13, 2026-12-24 ([record](riverX13-replug.md)) |
| Charging is off after an emergency restart during a charge, cable in | **proven** twice, 2026-12-24 ([record](riverX13-controller-charge.md)), with the older test kernel and test module, into riverX12, the chip's timer off |
| The chip's own timer ends the current about 137 s after the last confirmation | **proven** on riverX13 with a running kernel (same record). **Open: a frozen kernel** |
| After a kill or a hang systemd runs the off script in time | **proven** on riverX12 without a driver, so without a charge ([record](riverX13-controller.md)). During a charge: PC, then `try` |
| The switch-off modules load on riverX15 and riverX12 | **proven** in the rehearsal of 2026-12-24, over a register that already read 00 |
| The check at the start of riverX12 | tested on the PC; **open** on the phone: sitting |
| The ADC and the gauge are there in time at a real start | **open**, so far the driver was only loaded on a running system: `restart` writes the time in its log |
| Driver loaded by a unit; unload at a shutdown in the right order; loaded again at the next start | tested on the PC; **open** on the phone: `restart` |
| Driver armed after a plain start from the internal storage. So far always from a RAM image started through Motorola's fastboot, which leaves `0x1366` different | **open**: `try` |
| The strict set and its count | tested on the PC, also with the unchanged controller; **open** on the phone. No test on the phone runs into a limit |
| The guard; the controller tied to it; every row of the failure table | tested on the PC; the kills **open** on the phone: `try` |
| `off` ends a running trial | tested on the PC, in a charge and in each long wait |
| Off holds over a restart | tested on the PC; **open** on the phone: sitting |
| Sleep with the armed driver, and a sleep ordered during a charge | **open**, never done on the phone: `try` |
| What an emergency restart leaves in the chip's timer when it was running (`0x1651`) | **open**. If it reads 42 the driver refuses at the next load, which is a fault, not a charge: `crash` |
| Charging off after Power is held during a charge | **open**, never run ([that step](river29-charge-reset.md)): sitting. The start-up check is meant for it |
| The driver's own shutdown handler | tested on the PC only; not needed while the unload works |
| Rare: a kernel warning if the battery is read at the very moment of the unload | known [limit](../../../docs/research/river-charging-display.md); harmless by the source, not reproduced |

## Phone tests, the smallest set

`build/riverX15-charging/charging.sh COMMAND`, phone on this PC's USB port. Times are estimates.

| | Command | Hands | Time | What it answers |
| --- | --- | --- | --- | --- |
| 1 | `try` | none | 20 min | Files under `/run`, nothing enabled. On, a charge, the controller killed, its fault holds for 90 s and against `on`, cleared, a charge, the guard killed, a charge, a 60 s sleep ordered during it, a charge, off, all files away, settings as before. The phone does it alone and ends switched off, also without the PC. Start at 3.85 to 4.04 V at rest |
| 2 | `enable`, then `restart` | none | 15 min | installed and running; one orderly restart **in the middle of a proven charge**: in the phone's log the controller ends the charge, it is read back as off, only then the driver goes; charge enable 00 at the start, driver loaded again, and after how many seconds. Without a charge within 7 min nothing is restarted and charging goes off |
| 3 | `crash` | none | 12 min | an emergency restart during a charge: 00, a fault, no driver; loads again once the fault is cleared. Passed: charging stays on |
| 4 | one sitting, **still open** | **yes** | 20 min | a) `river-charging off`, power off, on again by hand: driver not loaded; `on`. b) during a charge hold Power until the phone resets: 00 at the start and a fault, else the switch-off module. c) cable out, phone asleep, cable in: does it wake and charge? d) start riverX12 once from memory: the check has run and charge enable reads 00 |

- **First the battery below 4.04 V at rest.** `try` needs 3.85 to 4.04 V; for `restart` and `crash` it must be low enough that a charge starts.
- Between 2 and 3, if both parts of 2 passed, charging goes on by itself; the phone may be used.
- **Test 4 is open and stays open after 1 to 3:** Power held during a charge, a power-off by hand, waking by cable and the check on riverX12 are then not shown on the phone.
  It has no script of its own yet. It is written once 1 to 3 have passed, with the usual cues.
- 4 b: somebody stays at the cable. If charge enable reads on and does not go off, the cable comes out.

**Stop:** a reading of charge enable that is not 00 when it should be, a restart by itself, changed settings, or no contact after a restart. `charging.sh` then switches off. If off is
not verified, charge enable was on at the start or the phone did not come back in time, it also writes `state/stop` and refuses every further step until the cause is written here.

## Test 4: two rounds with somebody at the phone

Approval test 4: approved by Alexander on 2026-12-25 for 2026-12-26: both rounds with hands, the reset with the Power button during a charge and one start of riverX12 from memory included.

`build/saturday-desk/desk.sh COMMAND`, prepared for 2026-12-26. The rehearsal needs no line of its own: it does nothing that tests 1 to 3 have not already done, except one start of riverX12 from
memory. **It does not start riverX16**, because the [riverX16 record](riverX16.md) allows no other start before the outdoor run; it only looks whether `run.sh` would find something on the phone to
refuse. The rounds with hands need the line above to begin with "Approval test 4: approved".

| File | SHA-256 |
| --- | --- |
| `build/saturday-desk/SHA256SUMS` | `75773a26f453392ddb85e727835bb1e7ec82fda6f58b8edcb703e6be36e5605d` |

After an edit: `build/saturday-desk/sums.sh`, and the new sum here.

### Steps

Times are estimates. Each round begins in a window on the PC with a Start button. Before Start the phone is not contacted. Every step for a hand waits for a click, and has "Skip this" and
"Something is wrong". The buttons of a new page are dead for 0.8 s, against a double click. The PC chimes and the phone buzzes in the same way: 1 buzz for the next step, 2 at the end, 3 for a stop.

| | What happens | Hands | Passed if |
| --- | --- | --- | --- |
| **`leave`**, 13 min | | | |
| 4 a | `charging.sh off`; cable out, power off, SIM in, power on, cable in | 4 min | still switched off, driver not loaded, `1042` 00 at the start and now, and the log of the start before ends with a power-off. If the power-off is skipped, the window still asks for the SIM. A phone that is on again before Power is pressed is noted |
| sound | `charging.sh off` once more, then `build/riverX16-voice/run.sh stay` under its own record | none | `run.sh` says so. If not, riverX15 runs, and only sound in calls is missing. Not done if he goes without the SIM |
| **`back`**, 1 h | | | |
| home | `run.sh home` if riverX16 runs or its way home is not proven; then `river-charging on` | cable in | riverX15 runs, and the registers and the current show a charge |
| 4 b | one minute into a charge Power is held until the phone resets; up to three tries, each during a charge. "No reset" counts as an answer only from 30 s of holding | 1 min | `1042` 00 at the start, a fault, no driver. Then that fault is cleared and a new charge starts |
| 4 c | cable out for 22 min, nobody touches the phone and the PC does not contact it; cable in | 1 min | it slept by itself, the cable woke it, it charges. If it has not slept after 19 min, it gets one sleep ordered, so that the cable is still tested. "By itself" needs a named program that asked for the sleep, not the low-battery guard or the stay-awake helper. If he comes back early, what the phone wrote down still counts |
| by hand | the small checks still open in the [record of stage A](riverX15-daily.md#not-covered-by-the-acceptance-run): Bluetooth keyboard and headphones, a photo, a video, a recording, the torch, a tap, the FM app | 15 min | what the person says, and what the phone shows where it can |
| 4 d | `charging.sh off`; riverX12 started once **from memory**; then the way home | none | the check has run, `1042` 00, no driver |

At the end automatic charging is on, riverX15 runs, and the helper that keeps the phone awake runs if it ran before.

**4 d is not done from the boot menu, as test 4 says above and as the way back assumes: there is no menu to choose from.** lk2nd starts the default entry only. A start of riverX12 from the disk would need
a changed boot menu, which is a write. From memory the same kernel and the same check on the disk run, and the next restart is riverX15. What stays open is only the start of riverX12 from the disk.

**4 c comes after a charge of a few minutes.** Whether the phone also falls asleep after hours of charging is not shown.

`desk.sh rehearse leave` and `rehearse back` go the same way with nobody there, about 4 and 20 min. An ordered restart stands for the power-off, `sysrq b` for the held Power button, and a sleep of 60 s by order,
cable in, for the pause. **Not shown by a rehearsal:** riverX16, a power-off by hand and the SIM, the held button, sleep without an order, waking by the cable, all small checks.

### What is written on the phone

- `/tmp/river-desk`, in memory: two reading programs, the buzzer, one log. A transient unit `river-desk-nap`, at most 3 h, which ends by itself; on riverX12 `river-desk-alone`, a restart after 20 min
  if the PC goes away. Both are gone after the round.
- By the installed switch, as every day: `river-charging off` and `on`, and its files in `/var/lib/river-charging` and `/var/lib/river-charge`. After 4 b one fault is cleared, only if it is the
  expected one ("orderly") and charge enable was found off.
- 4 b is a hard reset with a mounted root filesystem, as in test 3; `sync` comes just before.
- **No** package, no file on a partition besides these, no boot menu, no flashing, no register. The USB voltage is not read while the driver is loaded.

### Stop rules

| If | Then |
| --- | --- |
| charge enable is on at a start of the phone where it should be off, or charging is not ruled out after the reset | `charging.sh off`, and charging stays off, also in later rounds, until the cause is written here and `build/saturday-desk/state/DISTRUST` is removed by hand |
| "off" cannot be proven, or the phone does not answer after the reset in 4 b | a red page: cable out. No other case shows it |
| battery above 42.0 °C while a charge is waited for | off, end of the round, and charging stays off until somebody switches it on. The last page says so |
| battery warmer than 34.0 °C, or 4 °C above the start of the running count | no charge begins; it waits up to 20 min, then 4 b is left out. At the end of the round charging is switched on as usual, with the controller's own limits |
| battery at rest below 3.90 V / 3.85 V / 3.77 V / 3.75 V | no riverX16 / `leave` proposes to charge first / no 4 c / no 4 b and no 4 d, and `leave` ends |
| a fault stands at the beginning of `back` | it is not cleared, charging stays as it is |
| the charger driver is loaded | no ordered restart, except the wanted hard reset |

After the first row riverX16 is not started either: the phone stays as it is, and only sound in calls is missing.

A skipped or failed step does not end the round, except when the phone cannot be reached any more, for example because the cable stays out after 4 c. The ceiling of a charge is the usual one.

### Way back

- Closing the window, "Stop the round", Ctrl-C and every failure end the same way: riverX15, charging as it was before `leave`, own files away. A stopped `back` ends with automatic charging on, except after a fault, heat or
  a reading that was not as it should be. `desk.sh safe` does that alone at any time and needs no approval.
- **One exception: `leave` stops while its window is open.** Then the page says that he can still go, without sound in calls, and charging stays off, as after a whole `leave`. `back` or `safe` switches it on again.
  Not with a battery below 3.85 V, because the outdoor run would refuse to start.
- If the window is closed while `run.sh stay` works, that part first runs to its end; then the phone goes home to riverX15.
- If the PC dies, nothing on the phone waits for it. A charge has the phone's own guard and the [strict set](#the-strict-set); any restart starts riverX15.
- If the phone hangs: only Power, at most 30 s, then Power once. Never both volume keys.
- Motorola's fastboot charges by itself. If the phone stops there after 4 b, it gets one `fastboot reboot`, at most two.

### Tests on the PC

In `tests/river-saturday-desk/`, 2026-12-25, all passed: `run.sh 1` and `2` for whole rounds of the real scripts against a made-up phone and a made-up person, and for the single parts; `run.sh 3` and `4` for 68 copies with one
protection taken out, each noticed. **They cannot show** how long Power must be held, whether the cable wakes riverX15, whether the text of the window is pleasant to read (only its size was measured, in a hidden window), or the real times.

## Writes

| Step | Where |
| --- | --- |
| `try` | `/tmp/river-charging`, `/run/river-charging-try`, `/run/systemd/system/river-charge*`; `/var/lib/river-charge` and `/var/lib/river-charging`, removed at the end |
| While charging | the count, `/var/lib/river-charge/count`, one line, at most once a minute; the controller's own marker as before |
| `enable` | `/usr/local/sbin/river-charge`, `-off`, `-driver`, `-guard` and `river-charging`; `/usr/local/lib/river-charge/river_pmi632_off.ko` and `river_pmi632_off-x12.ko`; five units and two added files in `/etc/systemd/system`; the two folders in `/var/lib` |
| Charger | by the driver as in the [ceiling record](riverX13-ceiling.md#writes-complete); by the switch-off module `0x1042` = 00 and nothing else |

`try` and `enable` ask for a root filesystem backup of at most 3 days that passes its check, and for the battery rule for writes.

## Way back

- `charging.sh off`, or `remove`. On the phone the same words after `sudo river-charging`.
- If the phone does not start properly with it: start riverX12 from memory (there is no menu to choose from: lk2nd starts only the default entry; [the way](riverX15-daily.md)); there nothing charges, and the check looks at its start. Then `remove`.
- **After a crash or a hard reset, before starting another kernel: cable out.** Afterwards `sudo river-charging status` must say "charge enable: off" before the cable goes in again.
  On riverX12 the check does this by itself; on Nura's kernel nothing on the phone could end such a charge.
- **Before an undo of stage A: `remove`.** Its script refuses while these units are there.

## To change together with it

- `scripts/river-battery-check.sh` reads the USB voltage, and on riverX13 such a read sometimes interrupted the charger's input. With the driver loaded it can interrupt a charge. It should take the cable from `0x1310` instead.
- The charging kits from RAM images refuse once a controller is installed: `remove` first.
- The acceptance and the checks of stage A expect no charger driver.
- `devices/river/fixes/README.md` gets a section, and the files of `phone/` go to `devices/river/fixes/charging-daily/`. Not to `fixes/charge/`: the controller's tests allow no loading script there.

## Tests on the PC

In `tests/river-x15-charging/`, 2026-12-24, all passed:

| Test | Covers |
| --- | --- |
| `test_driver.py`, 15 | the loading script in dash and BusyBox: every reason not to load, crashes, unclean ends, a start cut short, late ADC or gauge, the check on other kernels, five ways out |
| `test_guard.py`, 30 | the guard's rules one by one; its clock, which goes on while the phone sleeps; the strict set: each limit, what begins a new count and what does not, a series of full charges, unseen stretches, the number of writes |
| `test_units.py`, 27 | the real units under this PC's systemd, the unchanged controller about 50 times as fast, a made-up charger: the whole of `try`, also in BusyBox; shutdown order, hangs, kills, faults, off over a restart, `off` and `remove` during a trial, the way back on riverX12; the count with the real controller's own stop, a limit reached, `test-off`; `systemd-analyze verify` |
| `test_kit.py`, 14 | `charging.sh`, whole commands against a made-up phone, in the closed namespace without network; whatever did not pass ends off, also when the phone comes back late or the script is interrupted |
| `test_broken.py`, 50 broken copies | one protection taken out at a time; the other tests notice each, those that depend on time with the expected words |

**They cannot show** the real chip, a real shutdown or sleep, the start-up order on the phone, or the phone's systemd 262 (here 255).

## Open doubts

1. Nobody is told when charging stopped with a fault, except in the log and `status`. A message on the screen would be a next step.
   A charge that ran into the strict set looks the same: the phone simply no longer charges.
2. Every single failed reading during a charge is a fault that must be cleared by hand. In daily use that may happen too often.
3. Two programs look every 5 s while the phone is awake. What that costs on battery is not measured.
4. A phone in use may pass 38 °C or 43 °C on the board, and then charges little.
5. A sleeping PC whose port has power: never checked on the phone.
6. A very small race, left out of the tests: if the guard's `0` lands between the controller's reading of the driver and its next `1`, the charge starts again. It ends safe: after
   a pause the guard pauses again within about 10 s, after a fault it ends and systemd ends the controller with its off script.

## Files

`sha256sum -c build/riverX15-charging/SHA256SUMS`; the sum of that list must stand here. After an edit: `sums.sh`, the new sum here, and `try` again.

| File | SHA-256 |
| --- | --- |
| `build/riverX15-charging/SHA256SUMS` | `1d32e957e3e0b9c0768367acf52d1be7f6129e1957c177077195a2af2710ba1e` |

## Outcome

2026-12-24, first `try`: ended before anything started, because the phone's `sha256sum` (BusyBox) does not know `--quiet`. Nothing was placed or charged.
`charging.sh` now uses `-s`, the only change; its test unpacks and checks the files with BusyBox. The sum in the table is the corrected one.

**Tests 1 to 3 passed on 2026-12-24, so automatic charging is installed and stays on.** Nobody was at the phone. Test 4, the one with hands, was open then.

| Command | Result |
| --- | --- |
| `try` | passed, 13 min. Four charges started by the controller at 292 to 294 mA, battery 28.4 to 30.0 °C. Controller killed: charge enable off, a fault, which also held against switching on. Guard killed: charge off, controller ended. A 60 s sleep ordered during a charge: off before it, no fault, driver still ready, then a new charge. At the end off, settings as before |
| `enable` | first refused: `try` had left its own script and two empty folders in `/run/river-charging-try`. Removed by hand after checking that no trial ran, no unit was left and the driver was out. Then installed and running |
| `restart` | passed. Restarted during a charge of 293 mA: controller ended the charge, driver out, settings as before; `1042` 00 at the start, driver loaded again 14 s after the start |
| `crash` | passed. Emergency restart (`sysrq b`) during a charge: `1042` 00 at the start, a fault, no driver; on again after the fault was cleared |

**Rehearsal of test 4 without hands, 2026-12-25: both rounds passed.**

| Command | Result |
| --- | --- |
| `desk.sh rehearse leave` | passed, 1.5 min. After an ordered restart still switched off, driver not loaded, `1042` 00; `run.sh` would find nothing to refuse |
| `desk.sh rehearse back` | passed, 13 min. `sysrq b` during a charge: `1042` 00, a fault, no driver; fault cleared, a new charge. A sleep of 60 s by order during a charge, then a new charge. riverX12 once from memory: its check ran, `1042` 00, no driver; then riverX15 again. Charges of 254 to 294 mA, battery 27.0 to 27.3 °C at the readings |

**Test 4, round `back` with somebody at the phone, 2026-12-26: passed, in two goes.** Of test 4 only a is left, off over a power-off; it belongs to round `leave`.

| Part | First go | Second go |
| --- | --- | --- |
| 4 b, Power held during a charge | not shown: the charge had ended by itself just before | **passed**: reset after about 11 s of holding, `1042` 00 at the start, a fault, no driver; fault cleared, it charges again |
| 4 c, asleep, then the cable | not done: the script had switched charging off after 4 b | **passed**: asleep by itself 15 min after the cable came out, for 7 min; the cable woke it, and it charged again |
| 4 d, riverX12 from memory | passed: its check ran, `1042` 00, no driver | passed again |
| Torch, photo, Bluetooth keyboard | passed | passed |
| Bluetooth headphones, FM radio twice | passed | left out |
| Video | seen and heard; the phone's side was looked at after it had ended | left out |
| Sound recording | records, but far too quiet: speech about -33 to -40 dBFS | accepted; the level is still low ([why](../../../docs/research/river-loudspeaker-protection.md#without-a-new-kernel)) |
| Tap on the phone's keyboard | hardly felt: the theme asks for 7 ms at 0.2 strength | **felt**, with [a theme of our own](../fixes/README.md#local-settings-and-test-files-2026-12-10): 20 ms at full strength |

**Why the script called 4 b a failure in the first go, and why charging went on again.** It expected a fault and no driver, as after a reset during a charge. It found the driver loaded and no fault. The driver loads only
if the controller's mark of a running charge is not on the disk (`river-charge-driver`), and the controller takes that mark away only after it has ended the charge and read it as off. So the charge was over
before the reset. The readings fit: 4.159 V when the charge began, 4.185 V a minute later, and the controller stops at a reading of 4.19 V. Charge enable read 00 at every look, and no fault was missed. The
script now calls this case "not shown", and leaves 4 b out when a reading is 4.165 V or more. The other mistake of that round: the way home after 4 d was refused because tests on the PC looked like another
phone run, and the window then asked for a needless reset. It now tries again, and never asks for the Power button while the phone still answers.

- After the emergency restart `0x1651` read 00, so the driver was not refused. That answers the open row above.
- "Crash" here means a hard restart without any shutdown. A kernel that freezes is still untested.
- To mend in the kit: `try` should also clear `/run/river-charging-try`. Until then a restart of the phone clears it.
- Rows marked open above that these runs answer: the restart from riverX15 into riverX15, loading by the unit in the right order, the ADC and gauge in time, a plain start from the internal storage, the kills, and the sleep.
