# River development and experiment records

## Standing authorization (2026-12-15)

Alexander authorized routine River development as part of the daily-driver
roadmap. Continue research, builds, tests, SSH diagnostics, RAM boots, reboots,
temporary modules, reversible configuration and recovery to river29 without
per-step confirmation. Repeat authorized experiments within their recorded
limits. Finish independent work while a hardware task is waiting.

Ask for physical help when a test needs a cable change, accessory, phone
movement or someone at the phone. Ask once for a **new supervised charging
experiment** with its limits, stop conditions and recovery. That authorization
covers its setup, related runs, cleanup and retries within the same limits,
while the person remains available. A routine rebuild within that scope
requires recording the new checksum. A material change to the experiment or
its risk requires fresh authorization.

Get explicit approval for destructive flashing, partition or boot-chain
changes, irreversible operations, publication, patch submission and contacting
maintainers. Protected partitions and the prohibition on switching River's
active slot still apply. Preserve the verified backup, battery floors,
speaker limits and the river29 recovery path. Stop an unsafe run and recover
when possible. Diagnose and continue independent work. Resume only once its
stop condition has cleared, within the original authorized scope.

## Charging runs: Alexander's decision of 2026-12-21

No separate yes per charging run and no daily cap. Approving a plan approves the
supervised charging runs it lists, inside the limits it states; the only wait is for
Alexander to plug, unplug or be at the phone. Charge enable under Linux stays on only
while he is at the phone with the cable in reach, until the chip's cutoff or the reset
fallback is proven. Raising a limit beyond the approved plan, unattended charging,
installs and pushes still need their own yes. The records keep their `Approval:` lines;
they name the plan that approved them.

### Changed on 2026-12-24: charging without somebody at the phone

Alexander allowed charging under Linux without him at the phone, up to a full charge by the
[charge controller](../../../docs/research/river-charge-controller-design.md): 300 mA, from a PC port, stopping at
about 76 to 78 %, with every limit and alarm on. The decision was taken knowing that nobody can pull the cable then, that the
chip's cutoff was shown only with a test module, and that the controller had never charged. The limits for it are
in the record of the run. He added two conditions the same day: never charge above 90 %, and watch the temperature
sensors throughout. The controller's own stop stays at about 76 to 78 %. Still with their own yes: charging above the controller's stop, wall chargers, installs and pushes.
A stop that cannot be verified, or charging that survives a restart, ends charging without him until it is understood.

### Added on 2026-12-24: riverX15 and automatic charging

Alexander approved two installs: [riverX15](riverX15.md) as the daily kernel, and the automatic charging units on it. The units may be
installed and tested without somebody at the phone, including a forced crash during a charge, and **stay switched on only if every test passes**;
after any failed test they are switched off. The strict limits of the [charge record](riverX15-controller-charge.md) hold
meanwhile: 300 mA, the controller's stop at about 75 %, never above 90 %. He decided this knowing that nobody can pull the cable during these tests.
Later the same day he also approved: installing the [low-battery guard](../../../docs/research/river-lowbatt-short-trial.md), and starting
a test kernel with call sound (riverX16) from RAM once its review has passed, with nothing of it installed.
He also approved automatic charging on the [Mobian card](../../../docs/research/river-mobian-port.md), with riverX15's kernel and the same limits,
once every charging test on Nura has passed.
Still with their own yes: charging above the controller's stop, wall chargers, any other kernel.

### Added on 2026-12-24: call sound outdoors, phone sound, battery range

- riverX16 may be started from RAM for the outdoor run of 2026-12-26, so that calls have sound. Nothing of it is installed; a restart brings back riverX15.
- Changed on 2026-12-26: riverX18, which replaces riverX16, may be [installed](riverX18-daily.md) instead of started from memory; riverX15 stays in the boot menu.
- Tests may play any sound they need on the phone and use its vibration, microphones and temperature sensors without a yes for each.
  The written volume caps that protect the speaker stay.
- Every test keeps the battery between 20 % and 90 %, judged by the voltage at rest. The controller's own stop at about 75 % is unchanged.

### Changed on 2026-12-27: 95 % every day, 100 % on request

Alexander wants the most of this battery: a daily stop at about 95 %, and 100 % for one charge when asked. This replaces "never above 90 %" above.

- The way there goes in steps: 4.20 V first ([record](riverX18-ceiling.md)), then 4.33 V for about 95 % ([record](riverX18-95.md)), then about 4.37 V for 100 %. The chip holds about 25 mV more than its setting, so 4.40 V, Motorola's own maximum, is not a setting to use. **Each step has its own yes** and starts as a
  supervised charge of at most one hour at the phone. Until a step has passed and is installed, the daily stop stays at about 75 %.
- The phone is badly damaged; the battery's case is flat. **The temperature sensors decide**: above today's stop the limits are stricter than in daily charging, and a missing, stuck or
  odd sensor means no charge.
- **For now 92 % is the daily goal**, decided on 2026-12-27 after [the charge that ended there](riverX18-95.md#outcome-2026-12-27): the 4.33 V setting, ended by the falling
  current. 95 % would need another test. The controller and guard for it are not built yet.
- **Changed on 2026-12-28:** no separate step to 95 % any more. The next charge [aims at 100 %](riverX18-100.md), at 4.37 V; it is expected to end near 95 %. 92 % stays the daily stop.
- Installs of a higher limit and pushes still need their own yes. For wall chargers see [2026-12-31](#added-on-2026-12-31-one-fast-charge-from-a-wall-charger).

### Added on 2026-12-31: one fast charge from a wall charger

Alexander approved [one charge at a Dell wall charger](riverX18-dell-fast.md) with steps up to 3000 mA, 40 min or 1200 mAh, and nobody beside the phone.
For it he waived the rehearsals at the charger, the early voltage ends, the limits on how fast a sensor may rise, and the 3.80 V of the battery rule before a hands-on round. It passed.
The same day he approved [automatic charging from wall chargers](riverX18-wall.md), installed, up to 2000 mA and with nobody at the phone.
Still with their own yes: the 3000 mA step, a higher daily limit than 92 %, and pushes.

## Apps and packages: Alexander's decision of 2026-12-24

Any app or package may be installed on River's Nura system without a yes for each one. Unchanged: a fresh verified
backup and the battery rule before writes, no kernel package upgrade, nothing in the boot chain or the protected
partitions. Installs are recorded with their undo; the first ones are in [river-apps.md](river-apps.md).

The older approval sheets record their original scope and results. New
routine work uses experiment records under this policy.

## Battery rule (since 2026-12-12)

On riverX12 the percentage follows the current (on river29 it stayed at its boot value). It has not
been compared over a full charge yet, so battery decisions still use voltage.
Motorola's fastboot remains the routine charging path while Linux charging is under test. Estimated rest voltage: V_est = voltage_now + |current_now| x 0.25 ohm;
the installed guard uses 0.35 ohm and means since 2026-12-30. Levels from
the ATL table at 25 C (`fixes/dt/river-battery-jg30-atl-ocv.dtsi`):

| When | Rule | Left, about |
| --- | --- | --- |
| Any write to the phone (`/boot`, `/etc`, `/usr`, modules) | V_est >= 3.80 V and USB in | 38 % |
| Start of an unplugged run | V_est >= 3.85 V, watchdog running | 50 % |
| Before each hands-on round or load step | V_est >= 3.80 V, or first `sudo river-lowbatt hold WHY` | 38 % |
| Stop a test | V_est < 3.75 V, or V < 3.55 V twice, or battery > 42 C | 22 % |
| Power off (no USB) | V_est < 3.75 V, by the installed [guard](river-lowbatt.md), every 30 min | 22 % |

Check from the PC: `scripts/river-battery-check.sh write|start|round` (reads only; exit 1 =
refuse). Watchdog for unplugged runs: `scripts/river-batt-guard.sh`, copied to `/tmp` and run
as a root unit (see its header). The old default "3.6 V at rest" left only about 4 %.

## Cues in hands-on tests (since 2026-12-23)

One meaning per cue, for vibration and for PC chimes alike:

| Cue | Meaning |
| --- | --- |
| 1 buzz | Next step |
| 2 buzzes | The check is finished |
| 3 buzzes | Stop, put things back, look at the PC |

Rounds and "unplug now" are announced in words on the PC, never by a buzz count. The older records keep
the cues they were run with; there, two buzzes could also mean "started".

## What an experiment record contains

1. Kernel release, boot image path and SHA-256, module archive SHA-256, branch and commits.
2. What is new compared with the previous test kernel, and the review verdict.
3. Procedure and scope, with exact commands for hardware tests.
4. Pass criteria and stop conditions, with the battery rule below.
5. What a failure looks like and the way back.
6. Authorization and operator presence for supervised runs, plus dated results.

Keep the records with the hardware evidence.
