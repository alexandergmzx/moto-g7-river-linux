# River's charger driver

The source of the driver that charges River since 2026-12-31 from wall chargers at up to 2 A and from a PC at 300 mA ([guide](../../docs/guides/charging.md), [record](../../devices/river/approvals/riverX18-wall.md)), as two patches on the public kernel of [msm8953-mainline](https://github.com/msm8953-mainline/linux), tag `v7.1.3-r0`.

**For one phone, and not meant for submission.** It was made for tests on River: its limits, its names (`river_...`) and its checks belong to this Moto G7 and its old battery. Do not load it on another phone. Without `river_arm=1` it touches nothing.

| Patch | By | What |
| --- | --- | --- |
| [0001](0001-smb5-and-fixes-from-upstream.patch) | Casey Connolly, Robin Snyders, Pan Chuang, Vincent Cloutier | the SMB5 series and the fixes before it, from the kernel's power supply list, put onto 7.1.3, with the small change in the power supply core that they need. Not our work |
| [0002](0002-river-pmi632-charger.patch) | Alexander Gomez | the charger of the PMI632, and everything below |

## What 0002 adds

- An entry for the PMI632 with its own voltage encoding (3.6 V + 10 mV per step), and its node in `pmi632.dtsi`, switched off.
- **Charging only while somebody confirms it.** `river_confirm` takes a 1 at least every 20 s, each time after all checks; else it stops for good until the driver is loaded again. The chip's own timer stands behind it (`river_hw_deadman=1`).
- Checks every 5 s: voltage, temperature, current, the chip's state, and that the settings read back. A missing input or a charge held by the chip only pauses.
- The voltage by load: `river_float_mv=` 4200, 4330 or 4370.
- **Current in steps** for wall chargers that offer 3 A: `river_current_max_ma=` and `river_current`, 500 to 3000 mA. One step up at a time, at least 10 s apart; 3000 mA only below 4.25 V; back to 300 mA with every change at the socket. Tried up to 2000 mA.
- Quick Charge off, and no reading of the USB input's voltage or current: such a reading can restart the charger's input.
- What was in the chip before is put back at the end, also in a panic and at a restart.

River's device tree switches the node on and names the battery (`monitored-battery`, 4.20 V, 300 mA).

## How it is built and loaded

Both patches onto the tag, then `CONFIG_CHARGER_QCOM_SMB2=m`. River's module was built out of tree against the installed kernel 7.1.3-riverX18. Its programs load it with

    insmod qcom_smbx-float.ko river_arm=1 river_hw_deadman=1 river_float_mv=4330 river_current_max_ma=2000

The driver alone charges nothing: that takes the [programs](../../devices/river/fixes/README.md#automatic-charging-2026-12-31).

## Checked

- Both patches on `v7.1.3-r0` give `qcom_smbx.c` with the SHA-256 `af2677aa94cf0d49d1634146f812bda04f60a577ae94a10c917239c51050f602`, the source of the installed module (`efd1206f3ce0dcc8fb1302e728d109f44a92384985ece4c6af20a51f2bdd81e9`). The sums of the patches are in [SHA256SUMS](SHA256SUMS). A build from a fresh tree with only these two patches was not tried.
- On the PC: `tests/river-x18-fast/`, 60 cases on a made-up charger and 50 versions with one protection taken out. On River: [the fast charge](../../devices/river/approvals/riverX18-dell-fast.md#outcome-2026-12-31).
