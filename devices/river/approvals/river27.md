# Approval sheet: river27 (earpiece self-test, compass canary; vibration NOT tonight)

Rule: [README.md](README.md) and the lab's safety rules. Runs during the night of 2026-12-12 with nobody at
the desk, under the overnight plan Alexander approved.

## 1. The kernel

| | |
| --- | --- |
| Release | `7.1.3-river27-g15d1ff774576` |
| Boot image | `artifacts/river/river27/ramboot-7.1.3-river27-g15d1ff774576.img`, SHA-256 `942d495aa83f29abff51bd710d4625948604cebfd0e92e5880c89b6aa5bad264` |
| Module archive | `artifacts/river/river27/modules-7.1.3-river27-g15d1ff774576.tar`, SHA-256 `791870bdfbac480b86e37899810c68c3234747561ecd83a19c4a36cf1e0016be` |
| Branch | `river-test27` = river26 + 8 commits ([patches](../../../src/patches/river-test27/)): earpiece cap, AW8691 vibration (driver never reads 0x02), MMC5603 compass |
| Command line | `modprobe.blacklist=qcom_stats,aw8695,i2c_gpio,mmc5633`: the three new drivers load only by name |
| Test files | `artifacts/river/river27/test-files/ep-selftest.sh`, `cmp-canary.sh`, `spk-997-m20-2s.wav`, `tone-ana.py` |

## 2. Reviews

Code "safe to try with plan" (unattended: boot and earpiece); hardware safety "safe to try with
plan", unattended only for boot, earpiece and (if the plan includes it) the compass canary.
**Vibration is excluded:** its first load was marked "needs a person watching" (river10
review), which the safety rules never let a sheet cover; and a kernel crash mid-buzz would leave the
motor running with nobody there. It waits for Alexander (report).

## 3. Allowed actions (only these)

1. Module folder to `/usr/lib/modules/7.1.3-river27-g15d1ff774576/` (new folder, sum checked).
2. RAM boot by the hands-free route (image sum checked).
3. Boot checks: cmdline holds the blacklist; none of aw8695, i2c_gpio, mmc5633, i2c_algo_bit
   loaded; card bound with component `river-epcap:104`; FLL1 message at most once; whole dmesg
   clean otherwise; battery.
4. **Earpiece** (`ep-selftest.sh`): caps checked ('Speaker Digital Volume' max 104, a cset of 105
   refused); loudspeaker feeds pinned None; 'HPOUT1 Mono Mux' and 'HPOUT1 Demux' only read, never
   set; SPKOUT from SLIMRX1; top mic IN2L at PGA 0 records. Baseline (switch off), then a -20 dBFS
   997 Hz 2 s tone at 'Speaker Digital Volume' 64, 80, 92, 104. Silent at 104: stop, no other
   output tried, nothing louder.
5. **Compass canary** (`cmp-canary.sh`, last, after `sync`): `modprobe i2c_gpio`, then
   `modprobe mmc5633`, five field readings, both unloaded. |B| outside 25-65 µT is a finding,
   not a stop.
6. Reboot to river26 (the default entry).

## 4. Stop (no further step; back to river26; report)

Any unexpected reset (the compass pins may be protected: no retry); any ADSP state change; a
pin, i2c, Oops/BUG/WARN line; any cap check failing; the codec IRQ climbing; aplay or arecord
failure; a temperature zone up 5 °C; battery under 3.7 V.

## 5. Approval

Approved by Alexander on 2026-12-12 with the overnight plan ("River: overnight self-tests":
river27 with earpiece tones up to its cap and compass readings, booted only if both reviews
allow it; sound at any level: "Yes, any level"). Vibration was in that plan but is held back
here by the first-load rule.

## 6. Vibration (fresh yes, 2026-12-12)

Approved by Alexander on 2026-12-12 in chat, nearby: "yes, run the vibration test, I'm nearby".
Covers: `modprobe aw8695 max_play_ms=300` (first load), FF_RUMBLE buzzes of 300 ms (3x at the
default gain 0x0e, then one each at aw8691_max_gain 0x14 and 0x20), one of 1000 ms at 0x0e with
max_play_ms 1000; total on-time under 10 s; the mics (IN2L, IN2R, PGA 0) record a 3 s idle
baseline first and every buzz; `rmmod aw8695` at the end (holds the chip in reset). Stop: a
"Failed to stop" line, energy past a window, any i2c-0 error, Oops/WARN, battery under 3.7 V,
Alexander says stop; if it ever keeps buzzing, he holds Power to switch the phone off.

Placement: Alexander confirmed on 2026-12-12 that the phone sits where vibration cannot make it fall ("Also it is safe to vibrate, won't fall because of that").
