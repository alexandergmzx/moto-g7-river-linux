# River: automatic charging from a PC USB port (2026-12-23)

**The design of the first version.** What is installed today is described in the [guide](../guides/charging.md) and the [record of 2026-12-31](../../devices/river/approvals/riverX18-wall.md): it ends at about 92 % and takes wall chargers at up to 2 A. The pages below keep the first numbers. The program first
ran on the phone on 2026-12-23, without a driver ([record](../../devices/river/approvals/riverX13-controller.md)), and charged for the first time
on 2026-12-24 ([record](../../devices/river/approvals/riverX13-controller-charge.md)). No text here is meant for submission. **(assumed)** marks what was not seen on river.

| Part | Where |
| --- | --- |
| Controller | [river-charge.py](../../devices/river/fixes/charge/river-charge.py), to become `/usr/local/sbin/river-charge` |
| Off switch after any end of it | [river-charge-off.sh](../../devices/river/fixes/charge/river-charge-off.sh), to become `river-charge-off` |
| Units | [river-charge.service](../../devices/river/fixes/charge/river-charge.service), [river-charge-sleep.service](../../devices/river/fixes/charge/river-charge-sleep.service) |
| Driver change | branch `river-charge-controller`, commit `641b5d01ca5a`, on riverX13 (`5d3b9cbe9efd`); worktree `build/river-charge-controller/linux` |
| Host tests | [tests/river-charge-controller](../../tests/river-charge-controller/) |

## What it does

1. Cable in, a PC on the other end: measure the battery at rest for a minute.
2. Below 4.08 V at rest (about 75 % on the 25 C table): charge, 300 mA, float 4.20 V, as the driver sets them.
3. Stop near 80 %, let the battery rest, measure again, and stay off until it is below 4.03 V
   (about 70 %). A new plug-in, a start of the program or a pause goes by the 4.08 V of step 2.
4. After a fault: off, written to disk, and off until somebody clears it. A replug, a restart of the program or
   of the phone does not clear it.

Charging goes on only while the program confirms it to the driver every 5 s, each time after all checks. The percentage of
the gauge is used for nothing. The program never reads the USB input voltage or current ADC, writes no register itself
and never loads or unloads a module.

## Commands

| Command | Effect |
| --- | --- |
| `river-charge status` | what it does and why, the last end, one fresh reading; changes nothing |
| `river-charge stop` | off now, read back, and off until `river-charge start`, also after a replug or a restart |
| `river-charge faults` | the list on disk, and which one blocks charging |
| `river-charge faults clear` | allow charging again. If the driver itself stopped for good it also needs a reload |

Added to the three asked for, because "stop" and a fault need a way back: `start` and `faults clear`.

## The voltage at rest

With charging off and the PC feeding the phone, the battery current reads exactly 0, so the reading is the rest voltage once
the battery has settled. While charging, the reading is higher. From the samples of the
[first long charge](../../devices/river/approvals/riverX13.md#outcome-of-run-3-2026-12-23), at about 292 mA:

| Change | Difference |
| --- | --- |
| rest 3.8125 V to the first sample while charging | +83 mV |
| end of slice 1 to rest about 6 s later (3.9239 to 3.8431 V) | -81 mV |
| end of slice 2 to rest about 5 s later (3.9379 to 3.8630 V) | -75 mV |
| end of slice 3 to rest about 2 min later, after a restart (3.9834 to 3.889 V) | -94 mV |

So the difference is 75 to 95 mV, at the top of the "0.03 to 0.08 V" noted earlier or above it. The program does this:

- **At rest:** wait 120 s after a charge (10 s after a plug-in, 90 s after a boot), then the median of 12 samples in a row that
  lie within 20 mV. If the battery feeds the phone, 0.38 ohm x current is added, so a load cannot fake an empty battery.
- **While charging:** estimate = reading - current x R. R is learned at each start, from the samples of the first 40 s against the
  rest voltage just measured, and kept within 0.10 to 0.28 ohm. The upper bound keeps the estimate high, which stops early.
  Applied by hand to the samples above, 0.28 ohm gives 3.856 V for the end of slice 2 (measured 3.863 V, not settled) and 3.902 V for slice 3
  (measured 3.889 V).
- **Every 60 min, below an estimate of 4.04 V:** a pause of about 3 min, a real measurement, and R learned again.
- **Above that, no pause.** The chip should refuse a start within 100 mV below float, that is above about 4.10 V **(assumed)**, so a pause
  near the top could not be resumed. The next real measurement comes after the end.

**The first version stops at about 76 to 78 %, not 80 %.** 4.13 V at rest needs about 4.21 V while charging at 292 mA, more than
the float. The chip would have to hold 4.20 V and let the current fall, which was never seen on river. So the program stops at a reading of
4.19 V, about 4.10 V at rest. After the supervised charge to the limit has shown the falling current, the one constant
`CEILING_UV` can go to 4.21 V; the estimate of 4.13 V then ends the charge. Both are tested on the PC. The first
version also started again below 4.08 V, only about 20 mV under the stop. On 2026-12-24 that began a new charge 11 min after the first one
ended: the battery had settled from 4.090 to 4.079 V. `AGAIN_UV`, 4.03 V, now holds after a finished charge.

## Pause and stop

| | Pause | Stop for good |
| --- | --- | --- |
| In the driver | charge enable 0, read back; chip timer off; a new confirmation charges again | the same, settings put back, refused until the module is loaded again |
| Caused by | `0` written, no USB input; **new:** the chip holds the charge | no confirmation for 20 s, any failed check, suspend while charging, bark, bite, termination |
| In the controller | measured again, then charging may start | a fault |

A pause existed already, so the controller needed no new state. Two cases latched that are not faults, and these are the whole
driver change (one file, no new register write):

- **The cable leaves in the middle of a check.** The driver looked at the input, then at the charger state. If the cable went between
  the two, it saw "not charging" and stopped for good. It now looks at the input a second time.
- **The chip holds the charge itself:** state 0 (inhibit) or 6 (seen on 2026-12-20 while the chip restarted its input). Now a pause, and the
  confirmation returns `ECANCELED`. State 7 with the cable in, which is what a watchdog bite leaves, and state 5
  still stop for good.

`river_last_pause` (new, read-only) names the reason. The controller refuses a driver without it.

## Faults, interruptions, waiting

| Kind | Which | Then |
| --- | --- | --- |
| **Fault** | any failed or implausible reading while charging, the port detection and the USB device state included; battery outside 3.40 to 4.22 V, above 450 mA, outside 12 to 43 C or 8 C above the start; the same voltage and current 12 times in a row; charge enable off by itself; chip timer not running; chip state 5 or 7; driver stopped or gone; a refused confirmation; more than 12 h or 2700 mAh; current into the battery, or charge enable on, while off; an unclean end; any program error | off, on disk, stays off |
| **Off not verified** | `0x1042` does not read back as 0 | the same, "PULL THE CABLE", tried again every 5 s |
| **Interruption** | paused by the driver, chip state 0 or 6, no PC or a sleeping one, a wall charger or an unfinished detection, more than 15 s without a check | off, measured again; 6 within 30 min: off until a replug |
| **Waiting** | battery outside 15 to 40 C, or less than 100 mA in every sample for 2 min (the phone uses the power) | off, next try after 10 min; starts only between 17 and 37 C |
| **Top reached at once** | 3 charges in a row under 10 min | off until a replug |

Off counts as verified only by register `0x1042`. After the chip's own cutoff `0x1042` stays 1, so charging counts as real only with
state 1 to 4 in `0x1006`.

## What happens when

| Event | Behaviour |
| --- | --- |
| Unplugged | the plug-in bit (`0x1310` bit 4) ends the charge within 5 s; the driver does it by itself too |
| Plugged in again | a new measurement of about a minute first. A loose contact cannot start charging quickly |
| Awake PC | charging allowed. Seen on river on 2026-12-23, charging off: `state` configured, `suspended` 0, `0x1307` 11, `0x1308` 01 |
| Wall charger, power bank | first version: no charging. Since 2026-12-31 see [Which port](#which-port) |
| PC falls asleep while charging | first version: off within 5 s, an interruption; measured again after the wake. With the [rule for a sleeping PC](#a-pc-that-sleeps-or-is-off): goes on if the PC was seen awake since the cable went in |
| PC is switched off | the same, as long as the port keeps its power |
| PC wakes or starts, with a bus reset | the same rule: goes on. If the port's power drops for a moment: off, and only an awake PC starts it again |
| Program or phone starts again while the PC sleeps or is off | no charging until the PC has been awake |
| Screen blank | goes on. A sleep blocker is held while charging and measuring, not while the battery is high enough |
| Sleep ordered anyway | `river-charge-sleep.service` switches off first and forbids charging until the wake. If that unit fails to start, systemd does not run its end, so the controller itself drops the order once the phone has slept (boot clock against the clock that stops in sleep), or after 10 min awake. Without the unit the driver stops for good: a fault |
| Boot | off first. No start before 90 s, and only after a full measurement |
| Program crashes or is killed | systemd runs the off script at once, before the driver's 20 s run out. A marker on disk makes the next start a fault |
| Program hangs | systemd kills it after 12 s, then the same. If systemd hangs too, the driver stops at 20 s, its backstop at 25 s |
| Kernel hangs | only the chip's timer is left: bark after about 129 s, cutoff about 8.5 s later. The cutoff was measured with the test module, not with this driver and a hung kernel |
| Gauge frozen | both values equal for 12 rounds: fault. In 58 min of real samples the longest run was 2 |
| Disk full or read-only | no marker, no charge. A fault that cannot be stored is kept in memory and tried again every round; the marker stays until it is stored. Meanwhile `faults` shows it as held and `faults clear` says "NOT cleared" and returns 1 |
| Phone loses power while charging | the marker stays: a fault at the next start |

## Which port

**Since 2026-12-31 a wall charger is accepted too:** type DCP, or type 02 together with the Type-C offer of 3 A; Quick Charge off, no over-voltage, and no PC on the data lines (`configured`, `addressed` or `default`), three looks in a row. The rest of this section is about telling a PC.

Charging needs a host that has set up the phone as a USB device and is awake, and no wall charger. Read from the kernel source
the module is built for (USB controller dwc3, gadget through configfs, as river's logs show); **not yet checked on the phone:**

- `/sys/class/udc/*/state` must be `configured`. Alone that is not enough: on bus suspend dwc3 leaves it at `configured`.
- `/sys/class/udc/*/device/gadget.*/suspended` must be `0`. `composite_dev_prepare()` creates it for configfs gadgets too;
  `composite_suspend()` sets 1 when the PC suspends the bus, resume, reset and disconnect set 0. dwc3 passes the suspend on
  in the suspend event, or in the link state event on cores before 2.50a. No such file: no charging.
- An awake PC may also suspend an idle device (USB autosuspend). Then the phone may not draw 300 mA from it, so that is a pause too.
- `0x1308`, the charger's own detection, must not show DCP or Quick Charge (bits 3, 5, 6), and `0x1307` bit 0 must say it is finished.
  The first version used `usb_type`. That calls OCP (02) and floating (10) a wall charger, and river's register records show 01, 02 and 10
  on the PC port: the controller would have refused some PC sessions.

### A PC that sleeps or is off

Alexander has allowed charging from the desktop's port also while the desktop sleeps or is off (2026-12-30), with the same 300 mA and the same
limits. This version is tested on the PC and **not installed**; it is based on the [92 % version](../../devices/river/approvals/riverX18-92.md). The rule, in `Controller.host()`:

- The program itself has seen the PC awake in 3 rounds in a row (about 10 to 15 s) since the cable went in.
- Since then nothing pointed to another port: the count of the charger's `usb-plugin` interrupt (each coming and going of the input voltage) is the same,
  the plug-in bit is set, the detection is finished and shows no wall charger, and no round was missed for more than 15 s.
- The USB state is one of the known ones. Nothing about it is kept on disk, so a new start of the program needs an awake PC again.

A night with the PC off showed that this port keeps its power and that the interrupt count does not change at the shutdown or the start. What the state files show meanwhile at the desktop
is **not recorded yet**. From the source of the 7.1.3 kernel:

| What the bus does | `state` | `suspended` | Counts as |
| --- | --- | --- | --- |
| idle for 3 ms: PC asleep, or its USB controller stopped at the shutdown. The likely one with the PC off | configured | 1 | asleep |
| a bus reset, then idle: firmware, shutdown or start (`usb_gadget_udc_reset()`, then `composite_suspend()`) | default or addressed | 0, then 1 | off or starting |
| the controller reports a disconnect. On Qualcomm chips that follows the Type-C part's word about the cable, not the PC | not attached | 0 or 1 | off or starting |
| anything else, or no gadget | | | unknown: off, and the PC must be seen awake again |

Others have seen dwc3 stay at `configured` even [after the cable was pulled](https://lkml.iu.edu/hypermail/linux/kernel/2406.0/02433.html), on another chip; the same thread says that Qualcomm
chips report the disconnect when their VBUS_VALID bit is cleared. River did show "not attached" with the cable out. So the state never proves which port it is; the interrupt count does the work.

Recorded on 2026-12-30 at a laptop's port, every 2 s:

| The laptop | `state` | `suspended` | Input voltage | Interrupt count |
| --- | --- | --- | --- | --- |
| awake | configured | 0 | there | the same |
| asleep for 10 min (light sleep, s2idle) | configured | 1 | there | the same; awake again without a disconnect |
| off | not attached | 0 | **gone** | one more |

So this laptop cannot charge the phone while it is off, and the rule ends there as it should. The desktop's port keeps its power when the PC is off, and the desktop
sleeps deeper (S3): both are still to be recorded there before the install.

What could still fool it:

- A change behind something that keeps the voltage up: a hub or dock with its own supply, whose PC side is moved or pulled. The phone's own port is still the same one.
- A PC that changes its port from the main to the standby supply without a gap. The standby supply may be weaker; then the current falls and the charge ends after 2 min below 100 mA.
- A swap whose two voltage changes the chip never reports. None is known, but a swap within a fraction of a second was not measured on River.

The program cannot tell one PC from another: any PC that was seen awake, not only the desktop, may then sleep or go off.

The phone may sleep in the pauses of 10 to 60 min after warmth or a weak port. If it does while the PC is off, the missed rounds end the
charging until the PC has been awake: safe, but the battery may not be full afterwards. A sleep blocker in these pauses would keep
the phone awake on a port that may give too little.

A swap between two rounds is seen at the next round, so for up to 5 s the old answer counts. A wall charger that the chip does not recognise (float) looks like a port of a PC that is off, but only
the changed count is needed to refuse it. By the USB standard a suspended or not configured device may draw far less than 300 mA; for this port that is Alexander's decision.

The log gets one line when the PC falls asleep, goes off or wakes and that lasts 3 rounds. It names the USB state, so a night with the PC off records what the port showed.
The separate guard, the driver, the off script and the sleep unit do not look at the USB state at all.

## Low current samples

In 58 min of samples 14 of 674 were low for one reading, the lowest 145 instead of 292 mA, with normal registers.

**Looked at more closely** in the two charges of 2026-12-27, logged four times a second (29,128 samples while charging). A dip is more than 40 mA below the median around it:

| | Number | Length | Lowest | `0x1110` | Processor load |
| --- | --- | --- | --- | --- | --- |
| Short | 19 | 0.25 to 0.5 s | 164 to 253 mA | `80`, normal | peaks of 6 to 23 %, 0.2 to 0.4 % in between |
| Long | 3 | 1.5, 3.3 and 5.8 s | 58, 30 and -160 mA (out of the battery) | `a0`: the chip reports "input current limiting" | peaks of 10 to 21 % |

So the short ones go with short work of the phone, and in the long ones the phone needed more than the 500 mA that the charger takes from the port, and the battery gave the rest. That is how it should be, not a fault.
Not known: what the phone was doing in the three long ones; the current at the port itself was not logged. One low sample must not end a charge, so:

- "Too little current" needs less than 100 mA in every sample for 2 min. That is stricter than three in a row; one good sample starts it again.
- "Full" comes from the median of 6 estimates or from a voltage reading of 4.19 V, never from the current of one sample.
- A charger state outside 1 to 4 in `0x1006` ends the charge at once, with any current. `0x1107` is not read: together with a low current it could
  only end a charge sooner, and the driver already checks its upper limit.
- Voltage, temperature, over-current and cable act on one sample.

## Loading the driver

Open on purpose. The controller only waits for a driver that somebody loaded with `river_arm=1 river_hw_deadman=1`. The rule "never restart with
the charger module loaded" stands until the restart test has passed; only then can a unit load it at boot. That unit must
also decide what to do with `river_baseline` after an unclean end.

## Tests on the PC

| Test | Covers |
| --- | --- |
| `tests/river-x18-sleeppc` | the rule for a PC that sleeps or is off: nine possible USB states, start of the PC, cable pulled or swapped, port without power, new start of the program, every limit; each protection taken out once; install and undo |
| `test_controller.py`, 69 tests | whole charges on a simulated battery with five resistances, every row of the tables above that the program decides, every reading failing or nonsense, an unforeseen error in each of eight calls. After each fault: off, on disk, still off after a replug, 15 min and a new program, on again only after `faults clear`. Also a sleeping PC whose `state` stays `configured`, single, double and repeated current dips with and without a voltage dip, a failed sleep unit, and a fault while the disk is full |
| `test_process.py`, 7 tests | the real process: three signals, a kill followed by the off script under dash and BusyBox, the commands |
| `test_driver_pause.py` | the whole driver file on the simulated charger: 10 pause scenarios, and the older [dead-man suite](river-charger-hardware-deadman.md#host-test) with the same registers as before |
| 24 deliberately broken controllers, 3 broken drivers | the first version; all caught, after three gaps had been closed (run by hand, not kept) |

**What they cannot show:** anything about the real chip, the USB controller's state file, `systemd` killing and starting the units, or the
sleep order. The unit files passed `systemd-analyze verify` except for the programs not being installed.

## Build

`build/river-charge-controller/build-module.sh` builds `module/qcom_smbx.ko` with riverX13's release and symbols, so it fits the
existing riverX13 RAM image; a full kernel was not built. SHA-256
`8aaac07888dae229e01489a18eafce0f57667dbc0584767f0450be7ff58a8951`. It never ran on the phone.

SHA-256 of the program and its files (`test_process.py` compares them):

| File | SHA-256 |
| --- | --- |
| `river-charge-off.sh` | `b5e3aea51d8a95a8eae4b2d6786e79a449eecdbdb64b36a7c4371d8fa588ed5a` |
| `river-charge-sleep.service` | `6e37f9b4a5a63f4d0968206ed76b6e1fae2be8a5a97976d0d6b903b229c5365c` |
| `river-charge.py` | `8f7c80c1645b750dc24e2e0cd9ca489d9cbc3bfea36603c465d309881a5ac627` |
| `river-charge.service` | `df59bf1511931f916facc4edaa6968a927ed05bb7b08b5d86b07e931e7d0c086` |

## Before it may run on the phone

1. The restart test and the safety-stop test, as planned, and their driver changes joined with this one.
2. A record for a RAM trial: riverX13, this module, the program from `/tmp`, Alexander at the phone. First without charging:
   `status` with the cable in and out, and what `state`, `suspended`, `0x1307` and `0x1308` say for PC, sleeping PC and wall charger.
3. The supervised charge to the limit; then decide on `CEILING_UV`.
4. No other tool may use the driver at the same time (`charge.sh`, `charge-phone.sh`): the controller would switch it off and note a fault.

## Open questions

1. A fault after every single failed reading is strict. Keep it for the trial period, then look at how often it happens?
2. Should `stop` end at the next replug instead of holding until `start`?
3. Phosh: the gauge calls itself "charging" whenever the charger reports input power, so it would say so while holding at the top too. Not solved here.
4. Is the 8 C rise too tight for a phone that comes in from the cold?
5. After a finished charge, an unplug and replug while the phone sleeps is not seen. Between 4.03 and 4.08 V it then stays off until the next replug it sees. Accept that, or compare the plug-in with the time asleep?
