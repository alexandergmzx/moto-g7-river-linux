# River: a look at a Dell laptop charger on riverX18, no charging

Approval: pending
Rehearsal: none needed: the same program ran on River at the borrowed charger on 2026-12-29
Outcome: pending

The same test as [the look at the borrowed charger](riverX18-wall-look.md), with its limits, its reasons to pull the cable and its way back. Only the charger is another one.

Charger: Dell LA65NM190, 65 W. Label: 5 V 3 A, 9 V 3 A, 15 V 3 A, 20 V 3.25 A (read from a photo, 2026-12-30).

## Question

Does this charger offer 3 A at 5 V, and how does River's chip name it? If it looks like the borrowed one, the later steps can be tried here first.

## What is different

- **More than 5 V:** as at the borrowed charger, 9 V and more are normally agreed over USB PD, which River's chip does not have. Quick Charge is off while River's driver is loaded. The program watches for both and for over-voltage.
- **The cable** is probably fixed to the charger. Its plug has to be USB-C, without an adapter.
- **The laptop runs on its battery** while its charger is at River, about 5 min. River's test runs by itself; the laptop only shows the steps.

## Before it

- [ ] The plug is USB-C (seen by Alexander).
- [ ] River at 4.20 V or more, no fault standing, its own charging on, PC cable in.
- [ ] The laptop at 50 % or more. Its sleep settings stay as they are.
- [ ] Alexander's yes for this charger, entered above.

## Steps

`python3 build/laptop/window.py look`. The window gives every cable step: charger in for 2 min, out, 10 s, turned over, 1 min, out, 10 s, the laptop's cable in.
The Dell goes from the laptop into River only when the window says so, and back to the laptop at the end.

## Result

| Seen | Then |
| --- | --- |
| `1308=02` or `08`, `1506` low digit 2, the same both ways, no `PULL-OUT` | passed: the 300 mA rehearsal and charge can be tried at this charger, after their own record names it |
| less than 3 A offered, or another type | written down; no steps above 500 mA at this charger |
| any `PULL-OUT`, or a new fault | cable out, no second try before somebody has looked |

## Files

`build/riverX18-wall-look/look.sh`, unchanged: SHA-256 `a3ea127a6709ae596f03abd7f980f1f145130a7a7a2029b1aa3884348d878895`.
