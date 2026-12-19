# River supervised charging pulses (2026-12-15)

Three short charging pulses under Linux from a RAM-booted trial image: one stopped by hand,
one stopped by the 20-second confirmation timeout, and one more manual pulse to calibrate the
register-write trace. Alexander approved the runs and was at the phone for all of them. The
first approval covered an image that failed its preflight; he approved the replacement image
separately. Raw data: [log](../logs/2026-12-15-river29-watchdog-and-pulses.txt). This record was
moved out of the session notes on 2026-12-18.

## Verified build

RAM boot only; nothing is written to storage. Release
`7.1.3-river29-charger-disabled-g8437cb0261ec-dirty`; the string still says
`charger-disabled`, so identify these images by checksum. All files are under
`build/river-charger/supervised-trial/`.

| File | SHA-256 | Use |
| --- | --- | --- |
| `ramboot-panic/ramboot-7.1.3-river29-charger-disabled-g8437cb0261ec-dirty.img` | `059680a6205ab73ace926abffa7b59ab928a9b4e3c8e374407a3b6bfcd3426df` | All three pulses. `oops=panic` in the boot header |
| `ramboot/ramboot-7.1.3-river29-charger-disabled-g8437cb0261ec-dirty.img` | `e144ab1f6ca2e947f6723a5269a498f85a81fb9eb80580a81fdc7f6fe2458e15` | First preflight only; stopped before module load |
| `qcom_smbx.ko` | `ab2dbb1349ab29aa50d7cf0d3faa82955479e4b2a30895f78e98dbc43bc196fc` | The trial charger module, the same file for both images |

Both images exclude and blacklist `qcom_smbx`. Their separate device tree exposes the charger
node for manual binding; the regular one keeps it disabled. The module was staged under `/tmp`
only. The register list and limits come from the
[first-test guide](../../../docs/guides/charger-first-test.md), whose river2 image and
register-write table are historical.

## What is new against the river2 plan

The driver refuses a handover with charging already enabled and checks readback before it
configures the charger. It preserves `0x1653`, refuses an already enabled watchdog timer and
checks for an unexpected one while charging. In the River entry an unexpected bark latches a
stop without petting the timer; the other SMB2/SMB5 entries keep their own bark handler. An
expired confirmation latches a stop, and a fresh module load is needed to start again. The
[host test](../../../tests/river-charger/test_disable.py) exercised the River stop and the
unchanged non-River behaviour.

## Limits and stop conditions

- Float 4.20 V, charge current 1 A, USB input 500 mA: the values the chip already held.
- Preflight: two register snapshots a minute apart, both within the recorded limits, including
  `panic_on_oops` 1, charge enable clear, watchdog off and battery current within 50 mA of zero.
- The pulse script stops on voltage outside 3.40-4.23 V, current outside -150 to +700 mA,
  temperature outside 15-40 °C or more than 8 °C above the start, an input limit above 500 mA,
  or any failed read.
- Cable within reach throughout. Pull it if telemetry stops, the phone hangs, charge enable does
  not clear, or a limit is crossed.

## Procedure

1. RAM-boot, let the boot load settle, run both preflight snapshots.
2. Load the module with `river_arm=1`; verify charge enable is still clear and the limits read
   back.
3. Manual pulse: one confirmation, then `river_confirm=0` before its deadline. Verify `0x1042`
   bit 0 clears and the current returns to zero.
4. Only after that passed, timeout pulse: one confirmation, not renewed. Verify the shutdown
   and the latched stop.
5. Unload, compare the saved registers with preflight, return to river29.

## Outcome

**First preflight: stopped before module load.** The image reached USB and Wi-Fi SSH with the
charger module absent, charge enable clear and the expected limits. `panic_on_oops` read 0 and
the battery was supplying 268 mA, outside the permitted baseline. River returned to river29
with zero failed services and later measured about 5 mA of discharge.

**Replacement image.** It booted with `panic_on_oops` 1, and both preflight snapshots passed at
0 mA. The armed load left charge enable clear and read back the intended limits.

| Pulse | Battery current | Stop |
| --- | --- | --- |
| Manual | 298-360 mA after startup (the first sample after the stop still read 292 mA) | `river_confirm=0` cleared charge enable; the current settled to 0 mA; not latched |
| Timeout | 300-360 mA | At the 20 s deadline the driver cleared charge enable and latched; the gauge read 0 mA |

Peak battery voltage was 4.129 V and the temperature reached 28.3 °C. After unload all 25
saved register values matched preflight. Postflight showed charge enable and watchdog control
clear, and 0 mA at 4.022 V and 28.3 °C.

**Trace calibration, the same day, same image and module.** Both preflight snapshots passed.
One manual pulse delivered up to 358 mA at 27.5 °C. The isolated trace (PMIC map `0-02`,
register `0x1042`) captured one enable write and one disable write 7.196 s apart, with no
dropped events. The first gauge sample after the disable write still read 358 mA; postflight
read 0 mA. The gauge lags the register, so a cutoff experiment must allow for that when it
orders current samples against writes.

Tools and raw files, all under `build/river-charger/supervised-trial/`: `preflight.sh` and
`check-preflight.py`, `pulse.sh`, `trace-manual.sh` and `check-manual-trace.py`; results in
`pulse-*.txt` and `trace-*.txt`. Before the calibration the trace wrapper passed a no-op run on
river29, including its markers and the check for lost events, and the checker accepted a
complete fixture and rejected missing or incorrect writes and a failed stop.

## What this shows, and what it does not

Shown: the enable path, real current into the battery, the manual stop, the software timeout
with its latch, the register restore on unload, and the write trace.

Not shown: a hardware watchdog bite or current cutoff (the hardware timer was off), thermal
protection, termination, recharge, the stop paths for panic, restart and suspend, a cable pull
during a pulse, the recovery load after a reset, or anything longer than about 20 seconds.
The daily kernel river29 still never charges.

## Way back

Any restart boots river29. A hang or forced power-off runs no stop code and could have left
charging enabled, which is why the cable stayed within reach.

## Prepared afterwards, not run

Moved here from the session notes on 2026-12-19.

- **Charge command readback.** The next build of the trial module reads the charge command back right
  after enabling and before each confirmation, and the periodic guard does the same. An unreadable
  command or a mismatch latches a stop. It also refuses a new session if charging is already on.
  Host test passed, module `4b08b023bdfdf8c7a3b308b3ef1e372f328937fab568d80bd69d743964dacf15`,
  never run on the phone. Later builds replaced that file; the driver prepared for step 4 is in its
  [own record](river29-charge-stops.md).
- **Why this driver is not used for the cutoff test.** It keeps the hardware timer off and stops on a
  bark, so its own stop would look like a hardware cutoff. The cutoff test therefore has a module of
  its own that only counts the bark ([record](river29-watchdog-cutoff.md)). It passes only if the battery
  current falls before any software stop; a bark or the command register alone proves nothing.
- **Trace.** [`river-charger-trace-check.sh`](../../../scripts/river-charger-trace-check.sh) passed on
  river29 with the charger module absent: the trace instance took the filters for map `0-02` and
  `0x1042` and recorded one read of zero and no write. The write event records successful writes only.
