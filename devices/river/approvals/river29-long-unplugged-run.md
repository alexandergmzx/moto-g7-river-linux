# River29 long unplugged run

Alexander approved the plan with this run on 2026-12-18: 8 to 12 hours on battery with the
daily system as it is carried, the guard running, nothing written to the phone except its own
log folder. It is longer than the two hours of the
[touch-gauge run](touch-gauge-unplugged-run.md), hence its own record.

## Purpose

- The standby current of the phone as carried. It has only been measured on test kernels:
  30.6 mA asleep on river3, 84 mA and 51 mA on the touch-gauge image (cause of the
  difference not found).
- Two methods that do not share an instrument: the rest voltage before and after, and the
  gauge's own current samples in every sleep.
- Whether the current climbs with uptime.

## System and files

Installed kernel `7.1.3-river29-g8437cb0261ec`, booted from `/boot`, no test module. Its
percentage is frozen and it has no follow mode, so this run uses voltage only.

| File | SHA-256 |
| --- | --- |
| [`scripts/river-unplugged.sh`](../../../scripts/river-unplugged.sh) | `7d9c9ad3a30059267f1ea753b88b22bd60bfc0e41343b373896a2d325258e37b` |
| [`scripts/river-batt-guard.sh`](../../../scripts/river-batt-guard.sh) | `8be6d59daa71e3a99666d2550b5c789ad7a76175e581cfa8e9cac5a804d92a86` |
| [`scripts/river-rest-voltage.py`](../../../scripts/river-rest-voltage.py) | `577886490bb1458f3877a0cf1012abe36b30b9763ac185478d51e2ee9692a391` |

Host tests: [unplugged run](../../../tests/river-thermal/test_unplugged_run.py) and
[guard](../../../tests/river-thermal/test_battery_guard.py) under dash and BusyBox ash,
[rest voltage](../../../tests/river-gauge/test_rest_voltage.py).

## Procedure

1. Charge in Motorola's fastboot, boot river29, and let the cell rest with USB in. The ARMED
   phase logs the voltage once a minute; one hour of it makes the first rest voltage.
2. `arm-long-run.sh` checks the release, that the charger module is absent, and the voltage,
   then starts the run and the guard. The PC window turns green: ARMED.
3. Unplug: two buzzes = started, three = below the start floor, plug back in.
4. The phone measures, then repeats the last line until USB returns:

| Phase | Seconds |
| --- | --- |
| awake, screen off | 300 |
| sleep (RTC wake) | 540 |
| awake | 120 |
| sleep | 540 |
| then: awake 60, sleep 540, repeated | until USB returns |

5. Return: plug in, one short Power press (a cable alone does not wake it), two buzzes. The
   phone stays on the cable, awake, and logs the rest voltage for 60 minutes; then the PC
   collects the files and stops the run.

### Raw gauge current

Before and after each sleep the script reads the current FIFO of the PMI632 gauge, registers
`0x48a0` to `0x48af`, through the regmap debugfs file:

- Each read asks for one 9-byte line at offset 9 x register. In
  `drivers/base/regmap/regmap-debugfs.c` that reads exactly that one register. The offset is
  only right if no register is hidden before it; this map hides none (no access tables, no
  cache, `max_register` 0xffff).
- At start the type register `0x4804` must come back as `4804: 0d`, the value the driver
  itself requires. Every line also carries its address, and all 16 are checked. Otherwise raw
  reads stay off and the log says so.
- The driver freezes the FIFO while it reads, which is a register write. The script does not
  write: it reads the block until two passes in a row are equal (at most four passes). A slot
  changes once in 76.8 s and a pass takes milliseconds.
- `0x4809` is never read: a read probably clears it, and the driver needs it.

One count is 152.588 uA, signed, positive = discharge. A 540 s sleep fills seven of the eight
slots; their median is the current of that sleep.

## Limits

| | |
| --- | --- |
| Start floor | V_est 4.05 V (72 %), checked before arming and again after the unplug |
| Stop | V_est below 3.75 V, V below 3.55 V twice, above 42 C, or 3 failed reads |
| Power off | V_est below 3.65 V twice, or the run stopping for any reason with USB absent |
| Duration | plug in within 12 hours |

Without USB a stop therefore also ends in a power-off, at 22 to 29 % (the estimate read 22 mV
below the rest voltage in the last run, which brings the stop forward).

Unit limits count awake time only. 12 hours are 72 cycles of 603 s with 63 s awake each, 76
minutes; the longer first phases add 6 and the rest log 60: 2.4 hours. The guard gets 12, so
the phone may wait ARMED for up to 9 hours first. If no sleep works, all time counts as awake:
the guard's 12 hours can then end on battery, which stops the run and powers the phone off.

## Worst-case arithmetic

Percent of 3000 mAh, ATL table at 25 C, from the 4.05 V floor:

| Case | Mean current | After 8 h | After 12 h |
| --- | --- | --- | --- |
| like the 51 mA run | 54 mA | 58 %, 3.91 V | 50 %, 3.85 V |
| like the 84 mA run | 89 mA | 48 %, 3.84 V | 36 %, 3.79 V |
| no sleep works, screen off | 128 mA | 38 %, 3.80 V | 21 %, 3.74 V |

At 89 mA the guard's stop comes after about 15 hours, at 54 mA after about 24. The third case
meets the stop at about 10 hours, before the 12 are over, and the phone is then off.

## What is not protected

- A sleep that no alarm ends: the guard sleeps too. At 84 mA the cell lasts about 25 hours
  from the floor, so the 12-hour limit is the protection.
- A reset that lands on river29 on battery: the run and the guard live in `/tmp` and are gone.
  The system suspends itself after about 20 minutes idle, but nothing watches the voltage.
- A hard hang, with the processor or the screen on: nothing acts. At 250 mA the cell is empty
  after about 8 hours.

## Found off, or no buzzes

Plug in and press Power. If it does not start, leave it on the cable for a few minutes and
press Power again. Linux does not charge: the PC then takes the phone to Motorola's fastboot
for a top-up before anything else. A power-off by the guard or the stop hook is in the
journal (`battguard`, `river-unplugged`); `/home/user/river-long-run` survives it.

## Pass criteria

- Every sleep within 5 s of 540 s, or with a noted other wake; no guard trip.
- A rest voltage after at least 60 minutes on both sides, at 0 mA.
- `river-rest-voltage.py`: the mean current from the voltage and the one from the sleeps
  (plus the awake samples) agree within the voltage's bounds. After 8 hours +-5 mV is
  about +-4 mA, enough to tell 30, 51 and 84 mA apart.

## Rehearsal

2026-12-18 on river29, USB in, simulated unplug. Short schedule and the real schedule both ran
through: the gauge address check passed (`4804: 0d`), no torn raw reading, four 540 s sleeps
woke on time, the return was recognised, the rest log finished, the guard raised nothing and the
stop hook did not power off. On USB the raw words stay near zero, so no sleep current follows
from the rehearsal.

## Outcome

2026-12-19. **The run worked and standby is steady, but the two methods disagree by a factor of
about 1.44, so the true standby current is not established.** 8.45 hours on battery, 50 sleeps,
no failed suspend, no guard trip.

| | Gauge (scale never checked) | Rest voltage, at 3000 mAh |
| --- | --- | --- |
| Asleep | 30.4 mA (30.2 to 30.5 after the first sleep) | 47.7 mA (43.3 to 52.2) |
| Whole time | 34 to 35 mA | 50.0 mA (46.0 to 53.9) |
| Charge | 291 to 296 mAh | 422 mAh (388 to 455) |

The voltage fell from 4.0968 to 3.9630 V: 14.1 % on the factory table (12.9 to 15.2), about
1.7 % per hour. The mAh and mA in the last column are conversions at the design capacity, not
measurements, and their bounds cover only +-5 mV.

| Criterion | Result |
| --- | --- |
| Sleeps on time, no guard trip | Met: 49 within 5 s of 540 s; the 50th ended early with the cable and Power key |
| 60 minutes of rest at 0 mA on both sides | Met before (72 min); about one minute short after (59.3 min). Neither voltage had settled: -3 and +6 mV per hour at the end |
| Both methods agree within the voltage's bounds | **Not met** |

What the data say about the difference:

- The gauge record has no gap: every 76.8 s slot of the run was read, and no two reads of one
  slot differ. One-second samples agree with it, but they come from the same gauge.
- The difference is also in the voltages during the run (ratio about 1.3 to 1.6), so it is not
  only a fault of the two rest voltages.
- Possible causes, not told apart: a cell with less capacity than its design (1.9 to 2.6 Ah if
  the gauge is right), a gauge that reads low, voltages not settled or on another branch of the
  table, or a mix. The stored 3047 mAh does not show a healthy cell: it equals the default of
  the factory profile.
- The current does not climb with uptime: +0.03 mA per hour.
- On the same gauge, river29 sleeps like river3 (30.6 mA) and far below the touch-gauge images
  (51 and 84 mA). Those are separate states, cause unknown; river29 was not in them here.

Next: check the gauge's scale against a known load, and rest at least two hours on both sides of
the next long run.
