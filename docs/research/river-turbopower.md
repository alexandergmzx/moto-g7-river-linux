# River: wall chargers and TurboPower (2026-12-27)

Research from published source, begun on 2026-12-27. **Since 2026-12-31 River charges by itself from wall chargers at 5 V and up to 2 A** ([guide](../guides/charging.md), [record](../../devices/river/approvals/riverX18-wall.md)); more than that is open. Nothing here is an approval.
Source of Motorola's values: the [LineageOS kernel for sdm632](https://github.com/LineageOS/android_kernel_motorola_sdm632/tree/lineage-23.0),
files `sdm632-river-common-overlay.dtsi`, `qpnp-smb5.c`, `smb5-lib.c`. It derives from Motorola's kernel; not compared with the stock one.

## Result

**On River, TurboPower looks like 5 V with up to 3 A, not 9 V.** After a Quick Charge 3 handshake, `mmi_heartbeat_work()` raises the
input in 200 mV pulses, at most 4, towards 5.2 V (`VBUS_INPUT_VOLTAGE_TARGET`): enough to make up for the cable. The init turns
the chip's autonomous voltage change off (`HVDCP_AUTONOMOUS_MODE_EN_CFG_BIT`).
Not excluded: the driver also has 9 V code (allowance 5 to 9 V, `DP_DM_FORCE_9V`), which an Android service could call. A trace of stock Android would settle it.

## Motorola's limits

| | Value |
| --- | --- |
| Input current, highest | 3000 mA (`qcom,usb-icl-ua`) |
| Charge current, highest | 3000 mA (`qcom,fcc-max-ua`) |
| Voltage, highest | 4400 mV |
| Heat steps | 3000, 2500, 2000, 1500, 1200, 900, 600, 300 mA |
| Ordinary wall charger (DCP) | 1500 mA, or 1800 mA by a build option |
| Quick Charge (HVDCP) | 3000 mA |
| Type-C source, 1.5 A / 3 A advertised | 1500 / 3000 mA |

Battery temperature zones (`qcom,mmi-temp-zones`: upper end, voltage, current below that voltage, current above it):

| Battery | Below | Current | Above it |
| --- | --- | --- | --- |
| 0 to 10 °C | 4.20 V | 1460 mA | 582 mA |
| 10 to 15 °C | - | 1460 mA | 1460 mA |
| 15 to 45 °C | 4.25 V | 3000 mA | 2000 mA |
| 45 to 60 °C | 4.20 V | 1460 mA | 0 |

## What River's own driver did on 2026-12-27

- Input fixed at 500 mA (`PMI632_LOCAL_FIRST_TEST_ICL_UA`), build limits 1000 mA input and 1500 mA charge.
- Quick Charge negotiation off (`0x1362`), so it asks for 5 V only.
- It tells DCP from SDP, but the daily controller refuses a wall charger.
- The chip has no USB PD. A Type-C charger can still offer 3 A at 5 V by its resistor.

## Steps, each with its own record, limits and yes

Where they stand on 2026-12-31: step 1 done at two chargers; step 2 skipped; step 3 done, and 2 A with the 3 A offer out of step 4. Open: the 3000 mA step, Quick Charge, and heat steps as fine as Motorola's.

1. **Look, no charging** ([plan](../../devices/river/approvals/riverX18-wall-look.md)): read `0x1307`, `0x1308` and the Type-C current offered. The voltage cannot be read safely.
2. **5 V, 500 mA input, 300 mA charge:** as from the PC, but the stop must work without a PC (today's permission comes over USB; Wi-Fi or on the phone).
3. **1 A charge**, then **1.5 A**, from below 4.0 V, with today's temperature limits.
4. **More than 1.5 A** needs the 3 A offer or Quick Charge 3, automatic input limiting (AICL) and heat steps. Decide after step 3.

The charger is borrowed, so the tests run from the laptop, which builds no modules. Steps 1 and 2 may do with the present driver and a new script.
Step 3 needs a driver with higher limits: built at the desktop beforehand, copied to the laptop, tested there.

Heat in the battery alone, with the measured 0.42 ohm (I²R, so an upper guess): 0.3 A 0.04 W, 1 A 0.4 W, 1.5 A 0.9 W, 3 A 3.8 W.

## The charger at hand: Motorola MC-681N, 68 W

Label: 5 V 3 A, 9 V 3 A, 15 V 3 A, 20 V 3.4 A, 11 V 6.2 A (read from a photo, 2026-12-27).
Newer than River. The higher voltages are normally agreed over USB PD, which River's chip does not have, so 5 V and up to 3 A is
expected. Not measured. The phone takes the current it asks for; the 68 W are not pushed into it.

## Measured at this charger (2026-12-29)

[The look](../../devices/river/approvals/riverX18-wall-look.md#outcome-2026-12-29): 3 A offered at 5 V, both ways round; detected as `02` ("OCP").

**What Motorola does with that** ([`smb5-lib.c`](https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-23.0/drivers/power/supply/qcom/smb5-lib.c)): OCP has the same type as a normal wall charger (DCP). With an ordinary Type-C cable and no Quick Charge the Type-C offer decides: 3 A offered, 3000 mA allowed.
Quick Charge may therefore not be needed: 5 V at 3 A are 15 W. New G7 phones took about that: 47 % in 30 min in published tests (looked up on the laptop, GSMArena and Tom's Guide), about 2.8 A on average.

**Not known:** what River's old battery takes above 0.5 A. Its resistance was measured only at 0.3 to 0.5 A, so it says little about 1 A and more. Short steps have to show it: 0.5, 1, 1.5, 2, 3 A, stopping at the first limit reached.
First come input limiting (AICL) and the heat steps. Whether the charger answers Quick Charge stays open; with it off it cannot be seen.

## The driver for more current (built 2026-12-30, never run on River)

**It ran on River on 2026-12-31** at a Dell charger: every step up to 2000 mA was taken and really came, 2.01 A at most ([record](../../devices/river/approvals/riverX18-dell-fast.md#outcome-2026-12-31)). The heading keeps its older words so that links to it hold.

Its source: [patches/charger](../../patches/charger/README.md). It is riverX18's charger driver with one more load setting, `river_current_max_ma`. Without it nothing changes: 300 mA into the battery, 500 mA from the charger.

- **Steps** of 500, 1000, 1500, 2000 and 3000 mA, set in `river_current` while River charges. Up one step at a time, at least 10 s apart; down at any time. The input limit is the step plus 200 mA, at most 3000 mA. All steps work in one load, because the driver may not be unloaded at the charger.
- **Only at a wall charger** (`08` or `02`) **with the 3 A offer**, looked at again every 5 s. When the source changes, or its signs are gone for a moment, it goes back to the low limits and charges on; when the cable goes, it pauses.
- **Stops for good** with Quick Charge on or an over-voltage, a charger chip that is too hot or does not watch its own heat, a battery below 15 °C, more current than the step plus 10 % and 100 mA, or a limit that does not read back. All earlier checks stay, also the 20 s dead-man and the chip's own timer.
- **Goes down to 2000 mA** by itself above 4.25 V, as in Motorola's table. This needs the higher voltage setting (4.33 or 4.37 V); at 4.20 V, 4.25 V is already a stop.
- **Back to the low limits** at every pause, stop, change of cable, panic, oops and restart. A charge never begins with a step left over.
- **Quick Charge stays off** after a stop while the cable is in; the older setting comes back at an unload with the cable out, or not at all if the driver is unloaded with the cable in, which is the safe side.
- **After a crash without an orderly end** at most 1 A and 500 mA are put back, as River has before any driver.
- `river_current` also shows what the chip limits by itself (input, heat) and its switching frequency.

A first reading by somebody else found four faults that had to be mended (a pulled cable could stop the driver for good, a bus error in a pause could keep a high step, a crash could leave high limits, the heat watch was not checked). All are mended, with tests, and read again; two smaller ones found then are mended too.
Tested on the PC only: 60 cases on a made-up charger, and 50 versions with one protection taken out, each noticed (`tests/river-x18-fast/`). The earlier tests pass too.

**Not tested:** the 3000 mA step and the cable's voltage drop.

**The script for the steps** was [written first](../../devices/river/approvals/riverX18-steps.md) and then rebuilt for the charge that ran.
The driver installed on River has no cap on what it puts back. After a crash at a high step it could find the high limits and put them back later. River's own charging is switched off during such a session and stays off after a crash; the script's way back looks for high limits first.

**Known limits:**

- If the whole phone hangs, the charge ends by the chip's own timer after about 136 s, also at a high step.
- Motorola also lets the chip limit itself by the temperature of the connector. River has that off (`0x1670` = `03`, `0x1282` = `c5`, 2026-12-21). Whether its sensor is there is not known, so before 2 A the script has to watch the sensor beside the charger closely.
- Motorola switches the charger at 600 kHz at 5 V (`0x1150` = `0f`). River's reads `08`, a faster rate if the usual formula holds; at up to 2 A the chip showed no heat.

## Open

- The socket is USB-C (said by Alexander), so the cable is USB-C to USB-C. The 3 A offer should then show on the Type-C side (CC),
  without Quick Charge. All earlier tests used a PC port. The original cable is there.
- Whether the charger also speaks Quick Charge: the label does not say.
- What the chip does with a TurboPower before the driver is loaded: the handover setting has Quick Charge on (`0x1362` = `0c`) and allows 5 to 9 V (`0x1360` = `08`).
  A start of the phone at a wall charger is therefore untried. The Dell does not speak Quick Charge, as far as known.
- Whether AICL works on River. At the Dell it had nothing to do: the input limit followed every step up to 2200 mA.
