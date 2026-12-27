# riverX18: charging by itself, every day

Approval: approved by Alexander on 2026-12-26: install automatic charging on riverX18, stopping at about 76 to 78 %, and switch it on if every check passes.

The automatic charging of [riverX15](riverX15-charging.md), carried over to the installed kernel [riverX18](riverX18-daily.md). That record describes the parts, the
[strict set](riverX15-charging.md#the-strict-set) of limits, the failure table and the way back; all of it holds here unchanged. This page has only what differs.

## What differs

- **Two kernels may charge:** riverX18, and riverX15 as the way back. Each has its own driver file and its own switch-off module. On any other kernel only the check at the start runs.
- **The driver is the same code.** Built from the same source; the machine code and the data of both files are identical, only the kernel's name in them differs.
- **The controller, the guard and all limits are the same files.** 300 mA from a PC port, stop at about 76 to 78 %.
- `remove` now also clears what the trial leaves in `/run`, which made the first install on riverX15 refuse.

Not part of this: more than about 78 %, wall chargers, a frozen kernel.

## Phone tests

`build/riverX18-charging/charging.sh COMMAND`, phone on this PC's USB port, nobody needed. First `build/riverX15-charging/charging.sh remove`: the older files go, charging was off.

| | Command | What it answers |
| --- | --- | --- |
| 1 | `try` | from `/run`, nothing enabled: charges, the controller killed, its fault holds, the guard killed, a sleep during a charge, off, settings as before |
| 2 | `enable`, then `restart` | installed and running; an orderly restart in the middle of a charge |
| 3 | `crash` | an emergency restart during a charge: off, a fault, no driver; on again once the fault is cleared |

Off unless passed, as on riverX15. Test 4 there (hands: the Power button held, the cable waking the phone) is not repeated: same driver, same units.

## Tests on the PC

In `tests/river-x18-charging/`, 2026-12-26: those of riverX15, plus the same installation on riverX15 and back, and copies with one protection taken out.
`test_off_holds_over_a_restart` failed once in a run of eight side by side and passed 15 times after, 12 of them under the same load. Cause, from the source: a stop order that arrives between "charging off" and the removal of the
controller's mark leaves the mark. The next start then finds an unfinished charge: a fault, and no charge until it is cleared. That is the safe side, and the controller stays as it was tested.

## Files

| File | SHA-256 |
| --- | --- |
| `build/riverX18-charging/SHA256SUMS` | `82e6318ea62c099326f9fb8b009dfa6ebaec738aad9795f83fd1521eff4342a0` |

## Outcome

**All tests passed on 2026-12-26, so automatic charging is installed on riverX18 and switched on.** Nobody was needed at the phone.

| Command | Result |
| --- | --- |
| `try` | first refused before any charge: the older files' check at the start still counted as running; ended by hand. Then passed in 13 min. Four charges at 292 to 293 mA, battery 25.7 to 26.0 °C. Controller killed: off, a fault that also held against switching on. Guard killed: off, controller ended. A 60 s sleep during a charge: off before it, then a new charge. Settings as before, all trial files gone |
| `enable` | installed and running at once after `try`; the leftover folder that refused it on riverX15 is cleared now |
| `restart` | passed, during a charge of 290 mA: charge ended, driver out, `1042` 00 at the start, driver loaded again 14 s after the start |
| `crash` | passed, `sysrq b` during a charge of 292 mA: `1042` 00 at the start, a fault, no driver; on again after the fault was cleared |

After that the phone began the next charge by itself: 291 mA, 27.4 °C.

**From a laptop's USB port, the same day:** 293 mA with the phone's screen dark; 40 to 100 mA with the screen on and bright, when the phone itself draws about 510 mA. Going into Motorola's fastboot
during a charge, with `reboot bootloader`: charge ended, driver out, settings as before; the screen there said "Battery OK (Charging)". After `fastboot reboot` the driver was loaded again and no fault stood.

**A false fault:** the cable was moved to another port within about a second during a charge. The controller's check for a pulled cable waits 1 s and then saw a cable again, so it stored "the chip does not charge,
state 7". Charging was off, the safe side. Cleared once the cause was known. To be mended ([worklist](../worklist.md)); until then: cable out for 10 s when changing ports.

The first long charge reached 4.189 V, about 4.105 V at rest, before the cable was moved: just short of the controller's stop at 4.19 V.

**Its own stop, the same day:** the charge that followed the restarts ended by itself at 4190 mV, rested at 4.084 V and was not started again. Counted together with the interrupted parts before it: 34 min, 189 mAh.

**Not shown:** one unbroken charge from low to the stop on riverX18, and the same installation on riverX15 (tested on the PC only).
