# River: what the battery display says while charging (2026-12-24)

Read in source, with old readings from the phone. **The fix is built and tested on the PC only; it has not run on the phone.**
No text here is meant for submission.

## Answer

The gauge does not say "charging" while holding. **Today it never says "charging" at all, also not during a charge.** The
[controller design](river-charge-controller-design.md#open-questions) (open question 3) expected the opposite. That would happen only
once the gauge is linked to the charger, because the gauge then looks at input power, not at charging. So a link alone is the wrong fix.

| Situation, cable in | Today (riverX12, riverX13) | With only a supplier link | With the fix |
| --- | --- | --- | --- |
| Charging | discharging | charging | charging |
| Holding at the top, charge enable 0 | discharging | **charging (wrong)** | not charging: plain battery icon |
| Charger driver not loaded | discharging | discharging, or no battery at all (see below) | discharging, as today |
| Cable out | discharging | discharging | discharging |

## How the state reaches the screen

| Step | Rule | Where |
| --- | --- | --- |
| Charger `pmi632-charger` | no input: Discharging. Otherwise `0x1006` bits 0 to 2: 1 to 4 Charging, 0 and 5 Full, 6 and 7 Not charging | `qcom_smbx.c`, `smb_get_prop_status()` |
| Gauge `qcom-qg` | Charging if a supplier is `online`, otherwise Discharging | `qcom_qg.c`, `qg_get_property()` |
| Supplier | needs `power-supplies` in the gauge's node or `supplied_to` in the charger driver. River has neither, so the core returns `-ENODEV` | `power_supply_core.c`, `power_supply_am_i_supplied()` |
| UPower 1.91.5 | takes the battery's `status` only; "Not charging" is `pending-charge`. A negative `current_now` always gives `discharging`, except for Full. From 90 %, `pending-charge` becomes `fully-charged` | `up-device-supply-battery.c`, `up-device-battery.c` |
| Phosh 0.59.0 | bolt only for `charging`; "charged" icon for `fully-charged`; every other state is the plain icon | `src/battery-manager.c` |

UPower does not use the charger's own `status`: it takes that supply as a power plug with `online` and nothing else.

## Evidence from the phone

- riverX13 on 2026-12-21, cable in: `gauge Discharging v=3879504 i=0`.
- riverX12 on 2026-12-20, cable in: UPower `state: discharging`, the Type-C plug `online: yes`, `energy-rate: 0 W`.
- The built device trees of both kernels have no `power-supplies` in `fuel-gauge@4800`.
- Charging off with the cable in, 2026-12-23: `1006=47`, `110b=95`, `i=0`. State 7 with valid input: the charger says "Not charging" and `online` 1.
- During the charge: `1006=03`, `i=292358`. The charger says "Charging". The gauge's status was not logged then; that it said Discharging follows from the source.

## Why it matters beyond the icon

- UPower takes "discharging" at 2 % or less as a reason to act, also with the cable in and the battery charging. With the fix **and
  the charger driver loaded** it does not, unless current really flows out of the battery. Without the driver, as in a normal boot today
  (riverX12 has no charger module, riverX13 blocks its loading), the gauge still says Discharging and UPower still acts.
- "On battery" needs `discharging` and no plug online. Loading the charger driver alone already adds a plug that is online, so the 15 min
  battery suspend rule stops applying while it is loaded, with or without the fix.
- The [low-battery guard](river-lowbatt-phone-trial.md) uses voltage and is not affected.

## The fix

One file, `drivers/power/supply/qcom_qg.c`, 44 lines: the gauge asks the supply `pmi632-charger` for its status, by name, as the charger
driver already asks the gauge. Commit `64ad6b759f0d` on the local branch `river-battery-display` (from riverX13), also as
`build/handson/display/gauge-status.patch`. The gauge file is the same in riverX12, riverX13, riverX14 and the controller branch, so
the patch fits all of them. The charger driver and the controller stay as they are.

- "Full" from the charger becomes "Not charging": the chip's limit is 4.20 V on river, about 80 %, and Phosh would show a full battery.
- No charger supply, or one that cannot be read: as today.
- The gauge reads the charger only while it holds the charger device's lock, and only if the supply is not being removed. The kernel holds
  the same lock while it unloads the driver and frees its data. Without this, `rmmod qcom_smbx` (a normal stop step in the charging kits)
  could free the data during a read; that would be an oops, and riverX13 restarts on an oops. The gauge only tries the lock: if the driver
  is just being loaded or unloaded, it says Discharging for that one reading.

Other ways, not taken:

- **`power-supplies` in the device tree:** the gauge would not register until the charger does (`power_supply_check_supplies()` returns
  `-EPROBE_DEFER`). The charger driver refuses to start unless armed, so a normal boot would have no battery reading at all. It would also
  say "charging" while holding.
- **`supplied_to` in the charger driver:** no start problem, but the same wrong "charging", and it changes the driver that was tested with charging.
- **A change in UPower or Phosh:** they do what the kernel tells them.

Known limits:

- Unloading the charger driver at the very moment the gauge looks it up can still log a kernel warning, because the core counts users
  (`WARN_ON` in `power_supply_unregister()`). It is harmless here: no freed data is read, and a warning does not restart the phone. A kit
  that treats any kernel warning as a failure would stop on it. The unload can also wait for one such read, a few register reads long. Not
  reproduced, read in source.
- Starting or stopping a charge sends no event. The icon follows at the next poll, up to about 30 s later. Plugging in or out is quicker.
- Reloading the gauge on a running system has a [known small race](river-prototypes-2026-12-10.md) on removal, so the fix belongs in the next RAM kernel.
- **(assumed)** Nothing else on the phone changes the icon; the packaged Phosh and UPower behave like their release sources.

## Test on the PC

`tests/river-display/test_display.py` compiles the charger's state table and the gauge's rule from the kernel tree: all 8 chip states, no input, no
charger, an unreadable charger, and a charger that is being unloaded or was just removed. It also runs the phone check on 8 invented readings, among them riverX13 as it is and a supplier link alone.
UPower and Phosh were read, not run.

## Check on the phone

`build/handson/display/check.sh` is read-only and needs no root. It prints each step, compares it with the one before and works out the icon.
It cannot see the screen. Run it on:

1. riverX12 as it is: `note no charger supply`, gauge Discharging.
2. the RAM kernel with the fix, charger loaded, charging off: Not charging, `pending-charge`, plain icon.
3. the same during a charge: Charging, icon with bolt.
4. the same after the controller stopped at the top: as in 2.

On riverX13 without the fix, step 2 gives `WRONG gauge`. That is expected.
