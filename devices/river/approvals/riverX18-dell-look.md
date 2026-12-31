# River: a look at a Dell laptop charger on riverX18, no charging

Approval: approved 2026-12-30 by Alexander, for one reading test at this charger from the desktop, without charging
Rehearsal: none needed: the same program ran on River at the borrowed charger on 2026-12-29
Outcome: passed 2026-12-30, identification only

The same test as [the look at the borrowed charger](riverX18-wall-look.md), with its limits, its reasons to pull the cable and its way back. Only the charger is another one.

Charger: Dell LA65NM190, 65 W. Label: 5 V 3 A, 9 V 3 A, 15 V 3 A, 20 V 3.25 A (read from a photo, 2026-12-30).
Second choice, not covered here: Lenovo ADLX65YAC2D, 65 W, only 2 A at 5 V and 9 V (3 A at 15 V, 3.25 A at 20 V).

## Question

Does this charger offer 3 A at 5 V, and how does River's chip name it? If it looks like the borrowed one, the later steps can be tried here first.

## What is different

- **More than 5 V:** as at the borrowed charger, 9 V and more are normally agreed over USB PD, which River's chip does not have. Quick Charge is off while River's driver is loaded. The program watches for both and for over-voltage.
- **The cable** is probably fixed to the charger. Its plug has to be USB-C, without an adapter.
- **It runs from the desktop**, so the laptop is not needed. The desktop follows River over Wi-Fi while the cable is at the charger.

## Before it

- [x] The plug is USB-C (said by Alexander, 2026-12-30).
- [x] River at 4.20 V or more, no fault standing, its own charging on but no charge running, PC cable in.
- [x] Alexander's yes for this charger, entered above.

## Steps

`python3 build/laptop/window.py look`. The window gives every cable step: charger in for 2 min, out, 10 s, turned over, 1 min, out, 10 s, the desktop's cable in.
The Dell goes into River only when the window says so.

## Result

| Seen | Then |
| --- | --- |
| `1308=02` or `08`, `1506` low digit 2, the same both ways, no `PULL-OUT` | passed: the 300 mA rehearsal and charge can be tried at this charger, after their own record names it |
| less than 3 A offered, or another type | written down; no steps above 500 mA at this charger |
| any `PULL-OUT`, or a new fault | cable out, no second try before somebody has looked |

## Files

`build/riverX18-wall-look/look.sh`, unchanged: SHA-256 `a3ea127a6709ae596f03abd7f980f1f145130a7a7a2029b1aa3884348d878895`.

## Observations on 2026-12-30

Alexander authorized a temporary pause with the driver loaded. The PC had been charging. After `river-charge stop`, preflight showed 4.224790 V, battery 24.6 °C, warmest board sensor 26.047 °C and charge enable off. The desktop ran the recorded look.sh under systemd with cable prompts in chat. The first orientation remained connected longer than planned while awaiting the flip.

All 567 consecutive phone samples had charge enable 00 and Quick Charge settings 08. No PULL-OUT or new fault. All 423 normal and 59 reversed Dell samples reported sink, 3.0 A, 1307=01, 1308=02, 1310=10 and 1506=02. This matches the Motorola offer. Input voltage and delivered current were not measured.

During Dell attachment the phone logged at most 24.7 °C battery and 27.476 °C board. Separate desktop monitoring over Wi-Fi saw peaks of 27.190 °C charger, 25.190 °C MSM, 25.047 °C PA and 27.428 °C XO. Wi-Fi briefly stalled, so the phone log is authoritative.

After the PC enumerated again, the monitor stopped and `river-charge start` restored automatic PC charging at the unchanged 92% limit. All three services active, controller measuring rest voltage. Local evidence in `build/river-power-audio/dell-raw.log` and `dell-live.tsv`. A charging rehearsal and supervised charge at the Dell remain separate work.
