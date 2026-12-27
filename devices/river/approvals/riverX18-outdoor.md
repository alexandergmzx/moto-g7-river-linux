# riverX18 outside with a SIM: calls, SMS, data, GPS, FM

Approval: routine test under the [standing authorization](README.md), run by Alexander on 2026-12-26 with the laptop. Nothing was installed.

Kernel riverX18, battery about 3.97 V at rest. The log with places and numbers stays on the phone.

## Outcome

| What | Result |
| --- | --- |
| **Calls out** | **Passed: 3 of 3 rang, were answered and ended properly, sound in both directions** on the earpiece (level 84) and the headset (level 76). The headphones sounded great. No kernel error in the call path |
| Call in | Passed by hand with the normal app: answered, sound in both directions |
| SMS | Sent and received |
| Mobile data | Passed: LTE, 10 of 10 pings, 44 and 47 ms, 1 MB at 1181 and 1865 kB/s |
| FM with RDS | Passed: 3 of 3 stations good by ear, sound level about -10 dBFS (indoors -17 to -35), station name and 6 texts on 91.3 MHz |
| GPS | Finds its position. First fix after 211 and 121 s, second start 25 and 18 s, median 3 and 4 satellites used, not under open sky |

**Next:** GPS under open sky, and a call or SMS that wakes the sleeping phone.
