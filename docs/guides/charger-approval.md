# Charger test on river: what you are asked to approve

One page for the decision. The full plan, the complete register list and the review history
are in [charger-first-test.md](charger-first-test.md). This river2 build never ran on the
phone; a river29-based build ran three supervised pulses on 2026-12-15
([record](../../devices/river/approvals/river29-charging-pulses.md)).

## What the test is

A supervised 10 minutes of charging under Linux with the local driver, on the test kernel
`7.1.3-river2` booted from RAM, with you at the desk and the phone in sight. Goal: see the
battery take current at the limits the chip already holds, then unload the driver and confirm
the phone is exactly as before, including that Motorola's fastboot still charges.

## The limits

| | First test | The chip holds today | Hard ceiling in the code |
| --- | --- | --- | --- |
| Float voltage | 4.20 V | 4.20 V | 4.40 V (the cell's maximum) |
| Charge current | 1 A | 1 A | 1.5 A |
| USB input current | 500 mA | 500 mA | 500 mA for this build |

## What the driver changes in the PMIC

Everything below is put back when the driver is unloaded, and each restore is read back and
logged. The driver writes nothing at all unless loaded with `river_arm=1`.

| Register | Change during the test | Why |
| --- | --- | --- |
| `0x1042` charge enable | 0 → 1 only while the loop on the phone confirms every 5 s; back to 0 within 20 s of the last confirmation, and on every stop | This is the charging itself |
| `0x1070`, `0x1061`, `0x1370` float, current, input limit | Rewritten with the same values they hold today, then read back | Makes sure the limits are what we think before charging starts |
| `0x1362` USB options | Fast-charge negotiation (HVDCP) off | Keeps the input at 5 V |
| `0x1366`, `0x1342`, `0x1365` input-limit source | The input limit is taken from `0x1370` | So that the 500 mA limit is the one the hardware applies (the last of these follows Motorola's driver and differs from the upstream series) |
| `0x1380` input-current auto-adjust | On, with periodic re-check | Backs off if the USB port sags |
| `0x1653` charger watchdog config | `0x8f` → `0x00` (the watchdog timer itself is already off) | As the upstream series does; nothing feeds a watchdog here |
| `0x1341` charger-type detection | Re-run at most 3 times after loading | May drop the USB link for a moment; SSH runs over Wi-Fi during the test |
| Interrupt setup for four charger interrupts | Enabled while loaded, disabled on unload | Battery over-voltage, plug-in, watchdog, input limit |

It also reads the ADC and the fuel gauge every 5 s (measurements, not settings).

## What protects the battery

- A loop **on the phone** confirms every 5 s and stops by itself at explicit limits (voltage
  above 4.23 V, temperature outside 15-40 °C or rising 8 °C, a frozen reading, any read error),
  and after 10 minutes. If the loop or the SSH link dies, the driver stops charging 20 s later.
- The driver's own trips: battery above float + 50 mV, temperature outside 10-45 °C, an error
  state of the charger, any failed register access, the over-voltage interrupt. A trip latches
  until the module is reloaded.
- The charge bit is cleared on unload, shutdown, restart, kernel panic and oops.
- You, and the cable.

## What does not protect it (the honest part)

- **A hard hang or a forced power-off runs no code.** Charging then stays on at 4.20 V with
  500 mA input until the cable is pulled. That is why the test is supervised and short.
- Temperature protection is software only, a 5-second poll of a new fuel-gauge driver. Whether
  the chip's own temperature protection is on is read in the pre-flight step; assume it is off.
- Nothing handles the end of charge. Motorola's driver has a PMI632-only workaround against
  charging on after termination. So the float stays at 4.20 V and the test stops long before
  full.
- All of the safety code has only been compiled and reviewed. The first armed load is also its
  first run.

## What can go wrong and what it costs

| If | Then |
| --- | --- |
| Anything looks off in the pre-flight reads | The module is never loaded; nothing was written |
| The driver refuses or backs out | It restores what it changed and says so per register |
| The phone hangs during the test | You pull the cable and hold Power; the recovery step in the plan puts the registers back from the saved line |
| The registers cannot be restored | Worst realistic case: Motorola's fastboot no longer charges until they are. A full PMIC power-down (battery empty, or held off) most likely resets them; unverified. The battery must be above 50 % at the start so there are hours to sort it out |

## What you say yes to, one at a time

1. Copying the `river2` module folder to the phone (new folder, without the charger module).
2. Booting `7.1.3-river2` from RAM (hands-free route).
3. The pre-flight reads are read-only and need no yes; you see the result before step 4.
4. Copying `qcom_smbx.ko` and the loop script to `/tmp` on the phone (RAM).
5. Loading the driver armed: `insmod /tmp/qcom_smbx.ko river_arm=1`. This is the first write.
6. Starting the loop, which starts the charging.
7. Unloading, the register comparison, then a reboot into Nura and a look at Motorola's fastboot.

Not approving is a fine answer too: the phone charges in Motorola's fastboot today, to about
80 % of the cell's design capacity, in about an hour and a half.
