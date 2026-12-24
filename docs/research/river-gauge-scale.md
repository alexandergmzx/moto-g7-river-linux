# River: why the gauge counts less than the voltage says (2026-12-24)

PC work on recorded logs; the phone was not contacted. **(source)** = read in code, **(assumed)** = not measured on river, the rest is
measured. Script: [scale.py](../../tests/river-gauge/scale.py); the raw logs are under `build/` (git-ignored).

**Answer: the cause is not established. A cell that holds less than the table says fits best.** Two simple gauge faults do not fit: one
factor of 1.44 at every current (it would need more power than the USB port gave) and a constant number of mA missing (two discharges
over the same voltages would then differ). Still open: a gauge that reads low only at small currents, or only while the battery
discharges. No record checks the gauge there, so **the true standby current stays not established**.

## The numbers again

A healthy 3000 mAh cell gives 30 mAh for each point of the table.

| Run | Rest voltage | Gauge | Table (ATL, at the battery's temperature) | mAh per point | Ratio |
| --- | --- | --- | --- | --- | --- |
| Discharge, night to 2026-12-21, both ends rested 90 min or more | 4.0963 to 3.8785 V | 516.9 mAh | 22.5 points | **23.0** (21.9 to 24.1) | **1.30** |
| Standby, 2026-12-19, end still rising 6 mV per hour | 4.0968 to 3.9630 V | about 293.5 mAh | 14.1 | 20.8 (19.3 to 22.6) | 1.44 |
| Charge, 2026-12-23, end read after about 2 min | 3.814 to 3.889 V | 282.1 mAh | 13.2 | 21.4 | 1.40, **not usable** |
| The same charge, end read after about 85 min | 3.814 to 3.851 V | 282.1 mAh | 7.8 | 36.2 | 0.83, **not usable** |

**The charge has no usable end.** Two minutes after charging the voltage was still falling: the next reading in the logs, at 0 mA with the
cable in, was 38 mV lower. That one is not safe either: no log shows that the phone stayed on the cable in between, and later the
same evening, after more restarts and short pulses, it read 3.827 V. The start was still falling too (3.825 to 3.8125 V in about an
hour at 0 mA). So this charge supports neither the cell nor the gauge.

The ranges are for 5 mV on each voltage. The night run is the best one: its schedule was wrong for a standby test, but its charge
count and its two rests are good. Read ten minutes after the cable, the same run would have given 1.38.

## The hypotheses

| Cause | Verdict | What decides |
| --- | --- | --- |
| Gauge reads 1.44 times too low at every current | **Excluded** (1.3 needs a charger without losses) | The power balance below. Also: the charger's own limit was 300 mA and the gauge read 292.2 mA, spread 1.1 mA; same chip, so weaker proof |
| A wrong constant in the driver | Excluded (source) | 152.588 uA per count is Qualcomm's value for gauge subtype 3; the phone read `4805: 03`. The other type is 2.0 times, not 1.4 |
| A constant number of mA missing (13 to 18 mA would explain either discharge alone) | Does not fit | The two discharges over the same voltages, below. The reading of 0 with the cable in excludes only a plain offset, not a loss that appears while discharging |
| Gauge low only at small currents, or only while discharging | **Open** | About 11 mA missing asleep and 50 mA awake (worked out by hand from the hours below) would fit both discharges with a healthy cell. The power balance was made while charging at about 410 mA and does not see this |
| Unsettled voltages | A part, 5 to 10 % | 1.38 against 1.30 on the same run. The night's loaded voltage, which needs no settled end, still gives 21 mAh per point; with 30 the fit misses by 18 mV instead of 4 |
| Table temperature or maker | Excluded | Night run: 22.5 points at 25 C, 22.8 at 40 or 50 C, 22.2 with the SCUD table |
| The cell holds less than the table says | **Fits best, not proven** | About 23 mAh per point between 4.10 and 3.88 V, 77 % of new, if the gauge is right |

### The power balance

The pulse of 2026-12-21 ran at the chip's 500 mA input limit and logged the port and the battery together:

```
power 12-21 pulse: port 2.44 W (4 readings, 0.4 V/A), battery by the gauge 1.69 W (16 readings, 1.54 to 1.87), phone idle at least 0.26 W
  the gauge can read low by at most 1.29 at 100 %, 1.18 at 92 %, 1.08 at 85 % charger efficiency; 1.44 needs 110 %, 1.30 needs 100 %
```

- 0.4 V/A is Qualcomm's scale for the PMI632 (source), not calibrated on river. With it the port current is 0.50 A, equal to the limit in
  `0x1370`. For 1.44 to be true the port would have to give about 20 % more than that.
- The pulse lasted 5 s; efficiency is assumed.

This limits the gauge only while charging and near 410 mA. It says nothing about 30 to 100 mA out of the battery.

### Two discharges over the same voltages

Both runs passed from 4.097 to 3.963 V at rest, at different mean currents. The night's loaded voltage is raised by what it recovered
at its end: 19 mV after 10 min, 28 mV after 90 min; the standby rest was read after 59 min, so about 25 mV (assumed, in between).

| Lift | Night, mean 57 mA | Standby, mean 35 mA | Constant shortfall that makes them equal |
| --- | --- | --- | --- |
| 19 mV | 272 mAh in 4.77 h | 294 mAh in 8.45 h | -5.8 mA (-8.5 to -3.4 for 5 mV) |
| 25 mV | 283 mAh in 4.96 h | 294 mAh in 8.45 h | -2.9 mA (-5.2 to -0.2 for 5 mV) |
| 28 mV | 289 mAh in 5.06 h | 294 mAh in 8.45 h | -1.2 mA (-3.7 to +1.7 for 5 mV) |

A healthy cell would need about 28 mA missing in the night but 15 mA in standby, so one constant number does not fit. What does fit: the same count
at both currents, so a smaller cell, or an error that grows with the current. Assumed: the recovery is the same at 3.96 V as at 3.88 V.

### The bands do not agree with one factor

Night run, mAh per point by band of voltage (12 mV added for the load):

```
4.07-4.04 V 19, 4.04-4.01 V 20, 4.01-3.98 V 21, 3.98-3.96 V 20, 3.96-3.93 V 20, 3.93-3.90 V 26, 3.90-3.88 V 28, 3.88-3.86 V 28 mAh/point
```

About 20 above 3.93 V and 26 or more below. This **suggests** that no single "full capacity" makes the percentage right everywhere, but it does
not show it: it is one run, with a fixed correction for the load and a table shape assumed to fit this cell. With 28 mV added the
bands scatter from 16 to 36, so the size of the step is not known. The capacity below 3.86 V was never counted.

The loaded voltage of the 2026-12-23 charge cannot decide anything: the result goes from 32 to 40 mAh per point with the R assumed
(0.36 or 0.28 ohm), because the cell was still settling into the charge.

## What it means

- Standby stays **not established**: 30.4 mA by the gauge, about 48 mA if the cell still held 3000 mAh. The limit of 1.18 from the
  power balance must not be carried over to 30 mA.
- "+9 points" is 281 mAh divided by the stored 3047 mAh, the profile's default and not a learned value. The voltage gives 13 points with the
  early end and 8 with the later one, so this charge shows no mismatch that can be trusted.
- Do not change the current scale. Do not change the full capacity yet: first count below 3.86 V.

## What to take from the next automatic charge

1. **Rest before:** cable in, 0 mA, at least 2 h without a restart; voltage and temperature once a minute. Start at 3.88 V or less and end at 4.05 V or more, to
   cover the same voltages as the night run (23.0 mAh per point).
2. **During:** time, voltage, current, temperature every 5 s, without gaps, as `sample t= v= i= temp=`. No restart before the rest is over.
3. **Rest after:** the same 2 h.
4. **Input current, the scale check:** `in_voltage_usb_in_i_uv_input` once a second for 60 s with charging off, and again about a minute
   into the charge, screen the same; compare the medians. At 292 mA and 90 % efficiency it should rise by about 104 mV; by 135 mV if the gauge is 1.3 times low, by
   150 mV at 1.44. The efficiency (85 to 95 %, assumed) moves this by about 6 %. The idle load moves single reads by 10 mV and more (median 48 mV, middle half
   46 to 53 mV), so three reads are not enough.

Point 4 needs a decision first: the charging kits read no USB input ADC at all. The current sense caused no dropout in 2400
reads with charging off, but it was not tested alone while charging. **Never read the voltage next to it** (`usb_in_v_div_16`): that one restarts the input.
A loop over all files of the ADC would read it.

Compare the charge's mAh per point with the night run **over the same voltages**; the script prints the charge, the bands above give the night.

| Charge, settled rests | Input rise | Meaning |
| --- | --- | --- |
| 21 to 25 mAh per point | near 104 mV | the cell: the gauge counts the same in both directions and at 58 and 292 mA; go on to its full capacity |
| 27 to 32 | near 104 mV | the cell is about healthy and the gauge **misses current while discharging**, or at small currents; standby is then higher than 30 mA. Next: a known load of 30 to 60 mA with the cable out (hands) |
| any | 125 mV or more | the gauge reads low while charging too; measure with a USB meter in the cable (hands) |
| between or outside | any | not decided; a cell can rest some mV higher after a charge than after a discharge (assumed) |

The input step alone cannot find a loss of 13 to 18 mA: at 292 mA that is about 6 %, as much as the efficiency is uncertain.

The charge count alone cannot separate the scale from the cell. The whole capacity needs a count from full down to about 3.4 V, for example as part
of the low-battery test, with settled rests at both ends.

## Commands

On the PC, no hands:

```
python3 tests/river-gauge/scale.py
python3 tests/river-gauge/scale.py --charge LOG --rest-before 3.880 --rest-after 4.090 --celsius 26
```

LOG has the `sample` lines of the charge; the voltages are examples.
