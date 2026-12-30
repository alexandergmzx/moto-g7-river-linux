# River: wall chargers and TurboPower (2026-12-27)

Research only, from published source. Nothing was tried on the phone, and nothing here is an approval.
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

## What River's own driver does now

- Input fixed at 500 mA (`PMI632_LOCAL_FIRST_TEST_ICL_UA`), build limits 1000 mA input and 1500 mA charge.
- Quick Charge negotiation off (`0x1362`), so it asks for 5 V only.
- It tells DCP from SDP, but the daily controller refuses a wall charger.
- The chip has no USB PD. A Type-C charger can still offer 3 A at 5 V by its resistor.

## Steps, each with its own record, limits and yes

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

## Open

- The socket is USB-C (said by Alexander), so the cable is USB-C to USB-C. The 3 A offer should then show on the Type-C side (CC),
  without Quick Charge. All earlier tests used a PC port. The original cable is there.
- Whether the charger also speaks Quick Charge: the label does not say.
- What the chip does with a TurboPower before the driver is loaded: the handover setting has Quick Charge on (`0x1362` = `0c`) and allows 5 to 9 V (`0x1360` = `08`).
  So no start of the phone at a wall charger until this is known.
- Whether AICL works on River.
