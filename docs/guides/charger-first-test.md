# Charger driver on river: first supervised test (river2 plan, historical)

The daily kernel does not charge the battery: the PMI632 is handed over disabled ([log](../../devices/river/logs/2026-12-10-charging-and-sleep.txt)).
This plan's river2 build never ran. **A later river29-based build ran three supervised pulses on
2026-12-15** ([record](../../devices/river/approvals/river29-charging-pulses.md)); hardware cutoff,
thermal protection, termination and recharge remain open. Local test work, not for submission.

| | |
| --- | --- |
| Code | Branch `river-charger3` of the kernel clone (`src/linux-msm8953`): seven upstream backports, the SMB5 series v4, and local commits adding a PMI632 entry with its safeguards. Patches: `src/patches/river-charger3/` |
| Kernel for the test | Built 2026-12-10: `7.1.3-river2-g97ba6d713a47` (clang 18, 818 modules, the charger module links). Never mix its modules with `river1` |
| Files | `artifacts/river/river2/` (sums in `artifacts/SHA256SUMS`): boot image `ramboot-…img` (`557cebe0…`; cmdline with `oops=panic panic=10 modprobe.blacklist=qcom_smbx`, the charger module is not in its initramfs), `modules-…-without-charger.tar` for the phone's `/usr/lib/modules/` (the charger module removed and `depmod` rerun, so it can be loaded neither by name nor by hardware match), `qcom_smbx-…ko` (`da14d845…`) to copy to `/tmp` for the test, the dtb (`7b8ed779…`, the reviewed one) |
| First-test limits | Float 4.20 V, charge current 1 A, input 500 mA: the values the chip already holds |
| Reviews | Two fix rounds. Last round: one reviewer "safe to try with the plan", one "needs fixes first" with two blockers, both in the plan; they are the corrections below. History: [prototypes and reviews](../research/river-prototypes-2026-12-10.md) |

## Rules

- **Never unattended.** Alexander is at the desk for the whole test, the phone in sight on a hard
  surface, and pulling the cable is always the last resort. A hard hang or a forced power-off
  runs no stop code and leaves charging enabled.
- Each step that boots the test kernel, copies a file to the phone or loads the module needs
  his yes in chat for that one command. He approves the register list below before the first load.
- Float stays at 4.20 V until charge termination has been observed and understood. Motorola's
  driver carries a PMI632-only workaround against charging on after termination; this driver
  has none.

## Corrections from the last review (these override the plan text further down)

1. **First load without `river_baseline`.** Load with `insmod /tmp/qcom_smbx.ko river_arm=1`
   only. The driver then takes the chip's own values as the state to restore and refuses to load
   if it finds its own leftovers. Compare its line `a stop will restore: river_baseline=…` byte
   for byte with the line built from the pre-flight reads. If they differ: `rmmod qcom_smbx`
   (which restores the chip's own values) and stop. Keep the driver-printed line off the phone;
   only that line is ever used for a recovery load. A hand-typed baseline with a typo would be
   written into the PMIC on unload.
2. **Recovery after an unexpected restart, as it can really be done.** Keep the cable out while
   idle. Plug it in only to send the boot command (`fastboot boot …`); for that minute the PMIC
   may charge at 4.20 V with 500 mA input and someone watches the phone. Unplug as soon as SSH
   over Wi-Fi answers. Read `0x1042` first, then the whole list. Do the recovery load (with the
   stored `river_baseline=` line) and the `rmmod` with the cable out; the driver needs no USB
   input for that.
3. **One sleep inhibitor for the whole session**, started in step 2 and ended after the final
   `rmmod`, not only around the loop:
   `setsid nohup systemd-inhibit --what=sleep:idle --who=charger-test --why="charger test" --mode=block sleep 3600 </dev/null >/dev/null 2>&1 &`
4. **The panic and restart handlers can hang** if any CPU was inside an SPMI transfer when the
   others were stopped. The window is one register access, but nothing reboots the phone then:
   if the log stops advancing for 15 s, pull the cable.
5. In the loop, the upper current limit of 1.2 A can never trip with a 500 mA input limit: add a
   check that stops when the current is above 700 mA (input limit not honoured). `stop()` and
   the loop's last line should also print register `1042`. Run `pkill -f charge-loop` from the
   root shell, not through `sudo pkill -f …`, which matches itself.
6. A dead-man expiry, a pulled cable and `echo 0` are pauses, not latches: any later root write
   of 1 charges again while the module is loaded. Unload the module to end a session.
7. In the plan below, read `river3` as the version actually built (`river2`).

## What the driver does

Branch river-charger3 adds one "LOCAL TEST ONLY: " commit (97ba6d713a47) on top of river-charger2 that fixes both blockers and all three majors in code; it compiles with W=1 without warnings, but nothing has run on a phone and the module link is still unverified. The phone was not contacted; the repo is unchanged (git status empty) apart from the new branch and worktree registration in the kernel clone.

All references are to \<SCRATCH>/charger3/linux/drivers/power/supply/qcom_smbx.c (SHA-256 bab550c2...6568). Every change is behind `local_strict`, so the other PMIC entries behave as in the series.

**What changed since river-charger2**

- **Stops that do not need the lock (blocker 1).** `smb_local_clear_nolock()` (:1305-1311) clears 0x1042 bit 0 with one regmap call and sets a module-wide latch. It is called from:
  - a backstop timer armed by every confirmation for river_confirm_s + 5 s (:1697-1705, armed at :1739 before charge enable is set);
  - a new oops notifier (:1812-1821);
  - the panic notifier (:1797-1805);
  - new restart and power-off handlers (:1828-1833, registered at :2696-2709), which cover emergency_restart();
  - unbind and shutdown, before they take the mutex (:2839, :2855). Suspend does the same clear without latching (:2886).
- **Baseline parameter (blocker 2).** `river_baseline=<25 bytes>` (:466-471) replaces the values found at load as the restore target.
  - Refused before any write if the count is wrong (:1229), if 0x1070, 0x1061 or 0x1370 differ from what the battery node gives (:1282-1287), or if it would suspend the USB input (:1273-1278).
  - Without it, a load is refused when all seven init-sequence registers already hold the driver's values, which is what a crash leaves (:1253-1255).
  - The driver logs the restore target as one ready-made `river_baseline=...` line (:1292).
- **Failed disable.** Disable is now write plus read-back, tried three times (:1317-1352). If it still fails, the check work retries every 5 s (:1658-1667), river_confirm is refused (:1725), and the three limit registers are not restored until 0x1042 reads 0 (:1399-1404).
- **Suspend.** A suspend that finds charging enabled stops for good; a failed disable refuses the suspend (:2877-2901). So the loop can not re-enable after a resume.
- **Latch is module-wide.** Probe refuses a second binding once anything has stopped (:2610-2616), so unbind/bind no longer clears it.
- **Smaller fixes.** 0x1107 is held to 500 mA, not 1 A (:1559). Register errors in the status work stop charging (:863, :880, :898, :928). `current_max` is no longer writable (:1107-1113, :1131-1133). The programmed selectors are compared with the pre-check (:2091-2101).

**Requirements A-F, as the code stands**

- **A.** Unarmed, the probe returns -ENODEV as its first statement (:2602-2607); nothing is allocated, read, written or registered before it. Load armed with `insmod /tmp/qcom_smbx.ko river_arm=1 river_baseline=<string>` (or `modprobe qcom_smbx river_arm=1 ...`).
- **B.** 25 registers are read and logged before the first write (:1219-1295, called at :2689; first write at :2742). Every stop disables first, then restores under the driver's masks and reads back with "restored", "unchanged" or "MISMATCH" (:1384-1435).
- **C.** At most 3 APSD re-runs per plug-in (:890-905, reset at :1866); input limit fixed at 500 mA (:406, :838-844, :929).
- **D.** Probe never enables charging. Only a river_confirm write does (:1745), for 20 s at a time.
- **E.** The trips are unchanged from the last round (:1516-1617) except the tighter 0x1107 gate; the overvoltage interrupt runs the latched stop (:1841-1845).
- **F.** A hard hang, a hardware watchdog reset or a long Power press still runs nothing. 0x1042 = 1 and the driver's init values then stay; whether a PMIC reset or Motorola's boot chain clears them is unknown.

**Decisions for Alexander**

- I kept `river_baseline` optional in the code, but the plan always passes it, including on the first load.
- Stops are stricter than asked: suspend while charging latches, and any stop needs a module reload.
- The oops notifier is an addition beyond the reviews. The catch: an oops inside the SPMI or regmap lock would hang in it, the same limit as the panic notifier.
- It is one commit of about 430 added lines; the pieces share the stop function, so I did not split it.

Files are in \<SCRATCH>/charger3:
- patches/ (0001-0014)
- linux/ (worktree)
- build/ (O= dir)
- build-final.log, build-final2.log, dtb.log, prep.log, olddef.log
- undef.txt, undef-new.txt

## Every hardware write (the list to approve)

"Restored on stop" says what unloading the driver puts back.

| Register | Value | When | Where in the code | Restored on stop | Risk |
| --- | --- | --- | --- | --- | --- |
| none (unarmed load, or a second binding after any stop) | no read, no write | Module loaded or autoloaded without river_arm=1; or unbind/bind after a stop in the same module load | qcom_smbx.c:2602-2607 (first statement of smb_probe) and :2610-2616 | Nothing to restore. | None. One dev_info line. |
| none (refused armed load) | reads only: 0x1340, 0x1042 and the 25 saved registers | Armed load that is refused before the first write: battery node check fails, river_baseline has the wrong count or unsafe values, the chip looks like this driver's leftovers and no baseline was given, or the restart handler can not be registered | qcom_smbx.c:2660, :2689 (smb_local_save :1219-1295), :2696-2709; first write is at :2742 | Nothing was written. | None. Each refusal logs '...; charger not touched'. |
| 0x1042 CHARGING_ENABLE_CMD, bit 0 | bit 0 = 0 (today already 0x00, so regmap sends no bus write) | Armed probe, first write, after the battery pre-check, the 25 reads and the handler registrations | qcom_smbx.c:2742-2744 | Always ends at 0, whatever was saved or given as baseline. | None on river today. Stops charging if a crash had left it on. |
| 0x1362 USBIN_OPTIONS_1_CFG, mask 0x6c | 0x08 in the mask (HVDCP auth off, HVDCP autonomous off, BC1.2 source detect on, HVDCP off). Current value not read yet. | Armed probe, init sequence entry 0 | qcom_smbx.c:2230-2261 (table), written at :2450 | Yes: saved or baseline bits 6,5,3,2 written back, full byte compared. | Input stays at 5 V. Differs from hand-over while the module is loaded and after a hard hang. |
| 0x1366 USBIN_ICL_OPTIONS, mask 0x01 | bit 0 = 1 (input limit taken from 0x1370). Current value not read yet. | Armed probe, init sequence entry 1 | qcom_smbx.c:2230-2261, written at :2450 | Yes: bit 0 written back, full byte compared. | Low. |
| 0x1342 CMD_ICL_OVERRIDE, mask 0x01 | bit 0 = 0. Current value not read yet. | Armed probe, init sequence entry 2 | qcom_smbx.c:2230-2261, written at :2450 | Yes: bit 0 written back, full byte compared. | Low. |
| 0x1365 USBIN_LOAD_CFG, mask 0x10 (ICL_OVERRIDE_AFTER_APSD) | bit 4 = 1 (deviation from v4, kept). Current value not read yet. | Armed probe, init sequence entry 3 | qcom_smbx.c:2230-2261, written at :2450 | Yes: bit 4 written back, full byte compared. | Hardware meaning unverified. Charging is refused if the effective limit 0x1107 reads above 0x0a (:1556-1563). |
| 0x1653 SNARL_BARK_BITE_WD_CFG, mask 0x8f | 0x00 in the mask (today 0x8f -> 0x00) | Armed probe, init sequence entry 4 | qcom_smbx.c:2230-2261, written at :2450 | Yes: back to 0x8f, full byte compared. After a hard hang it stays 0x00 until a load with river_baseline and an rmmod. | Clears 'watchdog bite disables charging' while the module is loaded; the watchdog timer is off (0x1651 = 0). |
| 0x1651 WD_CFG, mask 0xc2 | 0x00 in the mask (today already 0x00, no bus write) | Armed probe, init sequence entry 5 | qcom_smbx.c:2230-2261, written at :2450 | Yes (no change expected). | None on river today. |
| 0x1380 USBIN_AICL_OPTIONS_CFG, mask 0x9c | 0x14 in the mask (AICL on, periodic rerun on, AICL ADC off, no suspend on collapse). Current value not read yet. | Armed probe, init sequence entry 6 | qcom_smbx.c:2230-2261, written at :2450 | Yes: bits 7,4,3,2 written back, full byte compared. | Same value Motorola's driver writes for PMI632. |
| 0x1070 FLOAT_VOLTAGE_CFG, whole byte | 0x3c = 4.20 V (today already 0x3c, no bus write). Read back, must be 0x3c. | Armed probe, power-supply .init callback, charging disabled | qcom_smbx.c:2003 (write), :2022 (write-back of the previous value if the read-back differs) | Yes, but only once 0x1042 has read back as 0 (:1399-1404). Compared with the programmed value on every safety check. | The critical register. Code ceiling 4.40 V unchanged. A baseline other than 0x3c is refused before any write. |
| 0x1061 FAST_CHARGE_CURRENT_CFG, whole byte | 0x14 = 1000 mA (today already 0x14, no bus write). Read back. | Armed probe, .init callback, charging disabled | qcom_smbx.c:2056 | Yes, same condition as 0x1070. Compared on every safety check. | Code ceiling 1.5 A unchanged. A baseline other than 0x14 is refused. |
| 0x1370 USBIN_CURRENT_LIMIT_CFG, whole byte | 0x0a = 500 mA (always written; same value as today) | (a) armed probe, .init callback; (b) status work at the end of probe and 1.5 s after each plug interrupt while USB is present. No userspace write any more. | qcom_smbx.c:854 (the only write), cap at :838-844 and :929 | Yes, same condition as 0x1070. After any stop further writes are refused. | None: can not exceed 0x0a in this build. |
| 0x1341 CMD_APSD, bit 0 (APSD_RERUN) | bit 0 = 1 | Status work, only while USB is present and detection is not done after 3 polls; at most 3 times per plug-in, 1 s apart | qcom_smbx.c:900 (cap :890-896, reset :1866) | Not written back (command strobe); saved and compared only. | Re-runs charger-type detection on D+/D-; may drop USB networking up to three times after loading and after each plug. No battery risk. A failed write now stops for good. |
| Interrupt controller, at request: 0x1216 + 0x1214 (bit 2); 0x1316 + 0x1314 (bits 4 and 7); 0x1616 + 0x1614 (bit 1) | EN_CLR then LATCHED_CLR for the interrupt's bit | Armed probe, when each of the four interrupts is requested | qcom_smbx.c:2788-2803; drivers/spmi/spmi-pmic-arb.c:881-904 | Not restorable (strobes). Enable state is covered by the EN_SET compare. | Clears a pending latched status for these four interrupts. |
| Interrupt controller, at request: 0x1211-0x1213 bit 2 (bat-ov); 0x1311-0x1313 bits 4 and 7 (usb-plugin, usbin-icl-change); 0x1611-0x1613 bit 1 (wdog-bark) | SET_TYPE = 1 (edge); POLARITY_HIGH = 1; POLARITY_LOW = 1 for bat-ov and usb-plugin, 0 for the other two | Armed probe, set_type for each requested interrupt (3-byte masked write) | drivers/spmi/spmi-pmic-arb.c:818-856; numbers from arch/arm64/boot/dts/qcom/pmi632.dtsi:52-59 | Yes on unbind, failed probe and shutdown (table :1150-1171). NOT on a trip while the driver stays loaded; they follow at rmmod. | None known; interrupt configuration only. |
| Interrupt controller: 0x1214+0x1215 (bit 2); 0x1314+0x1315 (bits 4, 7); 0x1614+0x1615 (bit 1) | LATCHED_CLR and EN_SET for the bit (2-byte write) | Armed probe (unmask of each interrupt); on every resume from suspend for bat-ov, usbin-icl-change and wdog-bark; when the edge handler re-enables an interrupt that fired again while its handler ran | drivers/spmi/spmi-pmic-arb.c:793-816, :914 (IRQCHIP_MASK_ON_SUSPEND); kernel/irq/pm.c:105 | Enable is cleared at release; 0x1215, 0x1315, 0x1615 are saved and compared at the final stop. | None known. |
| Interrupt controller: 0x1214 / 0x1314 / 0x1614 (LATCHED_CLR); 0x1216 / 0x1316 / 0x1616 (EN_CLR) | the interrupt's bit | LATCHED_CLR every time one of the four interrupts fires. EN_CLR on every system suspend for the three non-wake interrupts (0x1216 bit 2, 0x1316 bit 7, 0x1616 bit 1), when the edge handler masks, and at release (rmmod, failed probe, shutdown). | drivers/spmi/spmi-pmic-arb.c:771-791, :914; qcom_smbx.c:2862-2863 | Strobes; nothing to restore. After release the enable bits are 0. | None known. A MISMATCH on 0x1215/0x1315/0x1615 at the final stop would mean the bootloader had one of these enabled. |
| SPMI arbiter, SoC side (not PMIC registers): per-interrupt acknowledge and accumulator-enable words | interrupt bit / enable word | With every interrupt acknowledge and unmask above | drivers/spmi/spmi-pmic-arb.c:776, :803 | Not applicable (controller state inside the SoC, reset with it). | None for the charger. |
| 0x1042 CHARGING_ENABLE_CMD, bit 0 | bit 0 = 1 | Only when userspace writes 1 to river_confirm, nothing has stopped before in this module load, USB input is valid and every safety check passed. The backstop timer is armed first. Never in probe. | qcom_smbx.c:1745-1747 (latch test :1725, checks :1733, timer :1739) | Always ends at 0 on every stop path. | THIS STARTS CHARGING at 4.20 V / 1 A / 500 mA input. A hard hang or forced power-off leaves it set. |
| 0x1042 CHARGING_ENABLE_CMD, bit 0 (under the lock, verified) | bit 0 = 0, then a read-back; up to 3 tries 50 ms apart; retried every 5 s from the check work while it does not read 0 | No confirmation for river_confirm_s (20 s); river_confirm = 0; USB input lost (checked every 5 s); any safety trip; overvoltage interrupt; a register error in the status work; system suspend (every suspend, charging or not); unbind; shutdown; final release | qcom_smbx.c:1330 in smb_local_disable (:1317-1352); callers :1357 latch, :1455 pause, :1660 retry, :2895 suspend | This is the stop itself. | If all tries fail the log says 'COULD NOT DISABLE CHARGING ... PULL THE CABLE' and the retries go on while the module is loaded. |
| 0x1042 CHARGING_ENABLE_CMD, bit 0 (without the lock) | bit 0 = 0, one masked write, no read-back; also sets the module-wide latch | Backstop timer (confirmation deadline + 5 s and the check work did not act); any kernel oops; kernel panic; restart and power-off handler chains (including sysrq-b and the reboot after a panic); first thing in unbind and shutdown. Suspend does the same write first, without latching. | qcom_smbx.c:1309 in smb_local_clear_nolock; callers :1702, :1818, :1802, :1830, :2839, :2855; suspend :2886 | This is a stop. The other registers are NOT restored by these paths; that needs the check work or rmmod, or after a restart a load with river_baseline. | Can hang if the oops or panic hit the same CPU inside the regmap or SPMI lock. Nothing runs on a hard hang, a hardware watchdog reset or a long Power press. |
| Restore writes: 0x1362, 0x1366, 0x1342, 0x1365, 0x1653, 0x1651, 0x1380, 0x1340 bit 0; 0x1070, 0x1061, 0x1370 only if 0x1042 read back 0; after interrupt release also 0x1211-0x1213, 0x1311-0x1313, 0x1611-0x1613 | the value read before the first write, or the river_baseline value if given, under the driver's mask; regmap skips the bus write where the bits already match | Every latched stop: safety trip, overvoltage interrupt, status-work error, suspend while charging, failed enable/disable, unbind, failed probe, shutdown; and when a retried disable succeeds | qcom_smbx.c:1407 in smb_local_restore (:1384-1435) | This is the restore. One log line per register: 'restored', 'unchanged' or 'MISMATCH'. | With river_baseline the driver writes values given by hand. The three limit values and the suspend bit are checked before any write; a typo in another byte would be written under the driver's mask at rmmod. Compare the driver's 'baseline ... chip has the same' lines before going on. |
| 0x1340 USBIN_CMD_IL, bit 0 | never written in normal operation; only the restore would write the saved bit, and a baseline with bit 0 set is refused | - | qcom_smbx.c:2726-2737 (probe skips the suspend), :1107-1113 (no writable property), :1273-1278 | Saved, restored to bit 0 = saved value, read back. | None. |
| 0x1643 BARK_BITE_WDOG_PET | 0x01 | wdog-bark interrupt only. Not expected: the watchdog timer is off. | qcom_smbx.c:1895 | Not restorable (strobe), not saved. | None (pets a watchdog that is not running). |
| ADC 0x3142-0x3147 on slave 2 (DIG_PARAM ... CONV_REQ), written by qcom-spmi-adc5, channel BAT_THERM | one conversion request | Every safety check (each river_confirm = 1 write and every 5 s while charging), through the gauge's temp property; also each time the loop reads the gauge's temp | qcom_smbx.c:1480-1510; drivers/power/supply/qcom_qg.c:215-232; drivers/iio/adc/qcom-spmi-adc5.c:39, :56, :59; ADC base arch/arm64/boot/dts/qcom/pmi632.dtsi:105-107 | No (ADC working registers). The gauge does the same today. | None beyond today's behaviour. |
| ADC 0x3142-0x3147 on slave 2, channels USB_IN_V_16 and USB_IN_I | one conversion request each | Userspace reads voltage_now or current_now of pmi632-charger while its status is Charging (uevents read all properties) | qcom_smbx.c smb_get_iio_chan (unchanged) | No (ADC working registers). | None known. |
| ADC end-of-conversion interrupt of peripheral 0x31 on slave 2 (LATCHED_CLR 0x3114; enable handled by the ADC driver) | interrupt bit | After each ADC conversion above, if the ADC driver uses its interrupt | drivers/spmi/spmi-pmic-arb.c:771-791. The ADC driver's interrupt use was not read line by line. | Not applicable; the ADC driver is loaded today and does the same. | None for the charger. |
| Gauge 0x4842 QG_DATA_CTL2 (burst average hold), written by qcom_qg | hold bit set, then cleared | The on-phone loop reads qcom-qg current_now every 5 s. Not caused by the charger driver. | drivers/power/supply/qcom_qg.c:175-195 | Released by the gauge driver in the same read. | None beyond today's behaviour. |

## Pre-flight reads (before the module is ever loaded)

Read-only, one register per read. Each line says what would stop the test.

- How: one register per read, read-only, as root, on the test kernel with qcom_smbx NOT loaded: `r() { dd if=/sys/kernel/debug/regmap/0-02/registers bs=9 skip=$((0x$1)) count=1 2>/dev/null; }` then `r 1042` etc., all appended to /tmp/pre.txt. Do not read 0x4809. Any read that returns nothing or an error: do not proceed. Copy pre.txt off the phone BEFORE the module is loaded; it is the reference for every later comparison and the source of river_baseline.
- 1004, 1005 (peripheral type/subtype). Today 02 / 80. Do not proceed if different.
- 1006 (charger status 1). Today 47. Do not proceed if bits 2:0 are not 7 (the charger is active without a driver). Record bit 6 (undefined downstream).
- 1007 (charger status 2). Today 08. Do not proceed if bit 1 is set (battery overvoltage) or the value is not 08.
- 100d (temperature status). Today 00. Do not proceed if any of bits 5:0 is set.
- 1010 (charger interrupt status). Today 00. Record; do not proceed if non-zero without an explanation.
- 1042 (charge enable). Today 00. Do not proceed if bit 0 is set. After an unexpected restart a set bit is the expected leftover: go to the recovery step instead.
- 1051 (recharge / inhibit config). Today 2d. Do not proceed if different; the start-voltage reasoning assumes inhibit is on (bit 0).
- 1060 (pre-charge current). Unknown today; record. No fixed stop value.
- 1061 (fast charge current). Today 14. Do not proceed if not 14 (the driver also refuses a baseline that differs from the battery node).
- 1067, 1068, 1069, 106a (termination current thresholds). Unknown today; record. No fixed stop value; all four at 00 must be noted before any charge-to-full session.
- 106b (termination / recharge sample config). Record. No fixed stop value.
- 1070 (float voltage). Today 3c. Do not proceed if not 3c. Above 50 (4.40 V): stop everything and reassess.
- 1072 (inhibit threshold, bits 1:0: 0/1/2/3 = float minus 50/100/200/300 mV). Record. The resting battery voltage must be below 4.20 V minus that threshold, or the charger sits in INHIBIT and the test shows nothing.
- 107d, 107e, 107f (recharge thresholds). Record. No fixed stop value.
- 1090 (JEITA enable). Record. 00 is what Motorola's kernel writes and means no temperature compensation in the chip: protection is then the driver's gauge-based trip and the person at the desk. Non-zero is not a stop, but 1092-10a3 must be decoded before going beyond the 10-minute test.
- 1092, 1093 (JEITA current compensation hot / cold). Record. No fixed stop value.
- 1094 to 10a3, 16 registers (JEITA thresholds). Record each. No fixed stop value.
- 10c0 (engineering charging config; bit 3 = analog termination current). Record. No fixed stop value.
- 1106 (ICL max status), 1107 (effective input limit), 1108 (AICL result). Record. No stop value before loading. After the armed probe 1107 must be at or below 0a; above 0a is a stop and the driver refuses to charge.
- 110b (power path status). Today 95. Do not proceed if bit 0 or bit 4 is clear (no valid USB input) or bit 6 is set (USB input suspended).
- 1211, 1212, 1213, 1215 (bat-ov interrupt type, polarity high, polarity low, enable). Record. Do not proceed if 1215 bit 2 is already set.
- 1282 (battery-interface ADC channel enable). Record. No fixed stop value.
- 1307, 1308 (APSD status and result). Record; 1307 bit 0 tells whether charger-type detection is done (if not, expect up to three re-runs and USB network drops after loading).
- 1310 (USB interrupt status). Today 10. Do not proceed if bit 4 is clear (no USB) or bit 3 is set (input overvoltage).
- 1311, 1312, 1313, 1315 (USB interrupt type, polarity high, polarity low, enable). Record. Do not proceed if 1315 bit 4 or bit 7 is already set.
- 1340 (USB input suspend). Today 00. Do not proceed if bit 0 is set (the driver also refuses such a baseline).
- 1341 (APSD command). Record; expected 00. Not a stop unless non-zero on two reads a minute apart.
- 1342, 1362, 1365, 1366, 1380 (init-sequence registers, never read so far). Record; these are what the driver must put back. Do not proceed if together with 1653 and 1651 they read exactly as the driver's own values (1362 bits 6,5,3,2 = 0,0,1,0; 1366 bit 0 = 1; 1342 bit 0 = 0; 1365 bit 4 = 1; 1653 bits 7,3:0 = 0; 1651 bits 7,6,1 = 0; 1380 bits 7,4,3,2 = 0,1,0,1): that is the leftover of an unclean stop, and the driver refuses it without a baseline.
- 1370 (USB input limit). Today 0a. Do not proceed if not 0a.
- 1610 (misc interrupt status). Today 00. Do not proceed if bit 1 or bit 2 is set (watchdog pending).
- 1611, 1612, 1613, 1615 (misc interrupt type, polarity high, polarity low, enable). Record. Do not proceed if 1615 bit 1 is already set.
- 1650, 1651, 1652 (watchdog). Today 00 00 00. Do not proceed if 1651 bit 0 or bit 1 is set (watchdog timer running).
- 1653 (watchdog bark/bite config). Today 8f. Do not proceed if different. If it reads 00, suspect leftovers: recovery step.
- Fuel gauge, same moment (cat /sys/class/power_supply/qcom-qg/{voltage_now,current_now,temp,health,capacity}). Do not proceed if any read fails, voltage_now is at or above 4,100,000 or below 3,800,000 at rest, current_now is outside -50,000..+50,000 with USB plugged, or temp is outside 150..350.
- Second pass one minute later of 1006, 1042, 1061, 1070, 1340, 1370, 1653: do not proceed if anything changed between the two passes.
- Build the baseline string from pre.txt, in exactly this order (25 values): 1362 1366 1342 1365 1653 1651 1380 1070 1061 1370 1341 1211 1212 1213 1215 1311 1312 1313 1315 1611 1612 1613 1615 1340 1042. Command: `B=$(for x in 1362 1366 1342 1365 1653 1651 1380 1070 1061 1370 1341 1211 1212 1213 1215 1311 1312 1313 1315 1611 1612 1613 1615 1340 1042; do printf '0x%s,' "$(grep "^$x:" /tmp/pre.txt | tail -1 | cut -d' ' -f2)"; done); echo "river_baseline=${B%,}"`. Do not proceed if any value is empty or the count is not 25. Store the line off the phone with pre.txt.

## Test plan

**Unattended charging with this driver is not acceptable.** This build has never run on hardware, and its river29-based successor only for pulses of up to about 20 seconds. Temperature and overvoltage protection are a 5-second software poll of a new fuel-gauge driver, not hardware limits. A hard hang, a hardware watchdog reset or a forced power-off leaves 0x1042 = 1 with nothing to clear it. The charger watchdog is off. There is no termination handling, although Motorola carries a PMI632-only workaround against overcharge after termination. What a reset leaves in the PMIC is unknown. Someone watches the phone for the whole test and can pull the cable.

Every step that boots the test kernel, copies a file to the phone or loads the module needs Alexander's yes in chat for that one command. Register reads over SSH are read-only. Nothing is flashed.

**0. Prerequisites (desktop)**
- A complete kernel + modules build from river-charger3, not just the module. The series changes struct power_supply_desc in the built-in core and CONFIG_MODVERSIONS is off, so river1 modules must never be mixed in.
- Its own release string: `scripts/config --file <O>/.config --set-str LOCALVERSION "-river3"`, then check `make ARCH=arm64 LLVM=1 O=<O> -s kernelrelease` is not river1's string. The modules in the initramfs and on the phone come from this build.
- Boot image from scripts/river-ramboot-image.sh with `--cmdline "<phone's /proc/cmdline> oops=panic"` and `--blacklist qcom_smbx`. The script adds `panic=10` itself (scripts/river-ramboot-image.sh:117-119). No `qcom_smbx.river_arm` on the cmdline or in modprobe.d.
- qcom_smbx.ko is NOT installed under /lib/modules on the phone; it is copied to /tmp and loaded by path.
- Verified backup exists (lab safety rule).

**1. Start conditions**
- Battery 15-35 degC, at rest between 3.80 V and 4.10 V (USB plugged, about 0 mA) and at least 50 % by the gauge. The lower bound is my own margin: if Motorola's fastboot did not charge afterwards, there must be hours of runtime left for the recovery step.
- With the inhibit threshold from register 1072 the resting voltage must also be below 4.20 V minus that threshold.
- PC USB 2.0 port only. Phone on a hard non-flammable surface, in sight.
- SSH over Wi-Fi, so a USB data drop or a pulled cable does not cut the session.

**2. Boot and check (read-only).** RAM boot through lk2nd.
- `lsmod | grep smbx` is empty; qcom_qg and qcom_spmi_adc5 are loaded.
- `cat /proc/cmdline` shows panic=10, oops=panic and the blacklist.
- `cat /proc/sys/kernel/panic_on_oops` = 1 and `cat /proc/sys/kernel/panic` = 10. If not: stop.
- `uname -r` is the river3 string.
- `command -v systemd-inhibit` prints a path and `systemd-inhibit --list` runs. If not: stop and choose another keep-awake method first.

**3. Preflight.** Read every register of the preflight list one at a time into /tmp/pre.txt. Apply the no-go values. Build the `river_baseline=` line (last preflight item). Copy pre.txt and that line off the phone now, before anything is loaded.

**4. Load armed (the first write; needs the yes).** `dmesg -w` in a second session, then:

`insmod /tmp/qcom_smbx.ko river_arm=1 river_baseline=<the 25 values>`

- Expected: "Generation SMB5", then 25 lines "baseline 0x.... = 0x.., chip has the same", one line "a stop will restore: river_baseline=...", then "charge limits: float=4200000 uV fast=1000000 uA input=500000 uA".
- Any "DIFFERS" line on this first load: `rmmod qcom_smbx` and stop.
- Any "charger not touched": the driver refused before writing. Stop and read why.
- Any "reads back", "differ from the pre-check" or probe error: the driver backed out. Read the "restored / MISMATCH" lines and stop.
- Read now: 1042 = 00, 1340 = 00, 1070 = 3c, 1061 = 14, 1370 = 0a, 1107 at or below 0a, 1006 bits 2:0 still 7. Anything else: rmmod and stop.
- `cat /sys/class/power_supply/pmi632-charger/device/river_confirm` shows charging=0 latched=0 disable_failed=0.

**5. The confirmation loop, on the phone.** It does not depend on the SSH link and holds the sleep inhibitor as long as it runs. Copy the script to /tmp/charge-loop.sh (a file on the phone: needs the yes).

Start, from a root shell so nothing asks for the PIN in the background:

`sudo -i`
`setsid nohup systemd-inhibit --what=sleep:idle --who=charger-test --why="charger test" --mode=block sh /tmp/charge-loop.sh </dev/null >/tmp/charge-loop.log 2>&1 &`

- Dry run first: the same command with `DRY=1` in front of `setsid`. The loop then reads and logs but writes no confirmation. Close that SSH session, and from a second one check `pgrep -f charge-loop`, `systemd-inhibit --list` and that the log keeps advancing for a minute. Then `pkill -f charge-loop` and start the real run.

```
#!/bin/sh
C=/sys/class/power_supply/pmi632-charger/device/river_confirm
G=/sys/class/power_supply/qcom-qg
r() { dd if=/sys/kernel/debug/regmap/0-02/registers bs=9 skip=$((0x$1)) count=1 2>/dev/null; }
up() { cut -d. -f1 /proc/uptime; }
stop() { echo 0 > $C; echo "$(date +%T) STOP: $*"; cat $C; exit 1; }
[ "$(cat /proc/sys/kernel/panic_on_oops)" = 1 ] || { echo "panic_on_oops is not 1"; exit 1; }
t0=$(cat $G/temp) || exit 1
now=$(up); END=$((now + 600)); last=$now; n=0; same=0; vprev=0
while [ "$now" -lt "$END" ]; do
  [ $((now - last)) -le 15 ] || stop "gap of $((now - last)) s (suspend or stall)"
  last=$now
  v=$(cat $G/voltage_now) && i=$(cat $G/current_now) && t=$(cat $G/temp) || stop "gauge read failed"
  [ "$v" -le 4230000 ] || stop "voltage $v"
  [ "$v" -ge 3400000 ] || stop "voltage $v"
  [ "$i" -le 1200000 ] || stop "current $i"
  [ "$i" -ge -150000 ] || stop "current $i (input gone?)"
  [ "$t" -ge 150 ] && [ "$t" -le 400 ] || stop "temp $t"
  [ "$t" -le $((t0 + 80)) ] || stop "temp rise $t0 -> $t"
  if [ "$v" = "$vprev" ] && [ "$i" -gt 50000 ]; then same=$((same + 1)); else same=0; fi
  vprev=$v
  [ "$same" -lt 12 ] || stop "voltage unchanged for 12 samples (gauge stale?)"
  if [ -z "$DRY" ]; then
    echo 1 > $C || { echo "$(date +%T) confirmation refused"; cat $C; exit 1; }
  fi
  echo "$(date +%T) v=$v i=$i t=$t"
  if [ $((n % 12)) -eq 0 ]; then for x in 1006 1007 100d 1042 1061 1070 1107 1340 1370; do r $x; done; cat $C; fi
  n=$((n + 1)); sleep 5; now=$(up)
done
echo 0 > $C; echo "$(date +%T) done"; cat $C
```

- The loop confirms every 5 s; the driver needs one every 20 s.
- It stops by itself after 10 minutes, on any limit, on a gauge read error, on a 15 s gap, on a frozen voltage, and when the driver refuses the confirmation.
- If the loop dies, the driver disables charging 20 s after the last confirmation, as long as the kernel is healthy. If the check work can not run, the backstop timer clears 0x1042 at 25 s. If the kernel oopses, the oops notifier and the panic path clear it and the phone reboots after 10 s.
- None of that covers a hard hang: then only the cable helps.
- First dmesg line expected: "charging enabled; next confirmation due within 20 s".

**6. What is read each minute.** The loop logs it; watch with `tail -f /tmp/charge-loop.log` and dmesg.
- Gauge voltage, current, temperature every 5 s.
- Every minute: 1006 (expected bits 2:0 = 3 full-on or 4 taper; 0 = inhibit), 1007 (bit 1 = 0), 100d (00), 1042 (01), 1061 (14), 1070 (3c), 1107 (at or below 0a), 1340 (00), 1370 (0a), and the river_confirm state line.
- Expected: current positive, roughly +100 to +550 mA; voltage rising slowly and well below 4.20 V; temperature up by a few degrees at most.

**7. Hard abort limits**
- Loop, automatic: voltage above 4.23 V or below 3.40 V; current above 1.2 A or below -150 mA; temperature outside 15-40 degC or more than 8 degC above the start; gauge read error; 15 s gap; voltage frozen for a minute while charging; a refused confirmation.
- Driver, automatic and latched until module reload: battery above 4.25 V or below 3.0 V; temperature outside 10-45 degC; 1070 or 1061 changed; 1370 or 1107 above 0a; overvoltage bit or interrupt; hard temperature or AFP bit; state PAUSE or DISABLE while enabled; any register read error; a failed write in the status work; gauge gone; suspend while charging.
- Person, then PULL THE CABLE FIRST and read registers afterwards:
  - the loop log has not advanced for 15 s;
  - any "Oops", "Unable to handle", "COULD NOT DISABLE CHARGING", "backstop", "MISMATCH", SPMI or regmap error in dmesg;
  - the SSH session and the phone both unresponsive;
  - phone warm to the touch; anything unexplained.

**8. The three ways to stop, and what each leaves in the PMIC**
1. Kill the loop or `echo 0 > .../river_confirm`. Charging is off at once (at most 20 s after the last confirmation if the loop was killed). 0x1042 = 00. The other registers keep the driver's values until rmmod. A new confirmation can start charging again.
2. `rmmod qcom_smbx`. Charging is cleared first without the lock, then disabled with read-back, then every register is written back to the baseline and read back. dmesg shows "stop (driver unbind)", "stop (driver released)" and one line per register; all must say "restored" or "unchanged". This is the normal end of every session, also after way 1 or 3.
3. Pull the USB cable. Works with a dead kernel. With a live kernel the driver clears 0x1042 within 5 s and the loop stops; then rmmod. With a dead kernel 0x1042 stays 01 and the driver's register values stay: leave the cable out and go to Recovery.

Last resort only: long Power press. It runs no stop path. Treat as way 3 with a dead kernel.

After a latched trip the registers are already back at baseline (except the interrupt type and polarity bits, which follow at rmmod); the module must be reloaded to charge again. Do not unbind/bind; the driver refuses it.

**9. Checks after rmmod.** End the first test after the 10 minutes with way 2 even if all is well.
- dmesg: no "MISMATCH".
- Read the complete preflight list again into /tmp/post.txt and `diff /tmp/pre.txt /tmp/post.txt`. Only status registers may differ (1006 bits other than 2:0 = 7, 1010/1310/1610, 1106-1108, 1307/1308).
- Every configuration register must be equal: 1042, 1051, 1060-106b, 1070, 1072, 107d-107f, 1090-10a3, 10c0, 1340-1342, 1362, 1365, 1366, 1370, 1380, 1211-1215, 1311-1315, 1611-1615, 1650-1653.
- Gauge current about 0 with USB in; 1006 bits 2:0 = 7.
- If something differs: record it and do not reboot yet. One reload with the same river_baseline line followed by rmmod is allowed (each needs the yes), because the baseline, not the chip, is then the restore target. If the difference stays, do an orderly power-off and go to step 11.

**10. After a reboot into Nura's own kernel.** Plain `reboot`.
- Read the preflight list again and diff against pre.txt (the copy kept off the phone).
- Expected: 1042 = 00, 1006 = x7, everything as before the test.
- If 1042 = 01 under Nura's kernel: unplug and decide.

**11. Motorola's fastboot.** `sudo reboot bootloader`. The screen must still say "Battery OK (Charging)". Leave it 10 minutes, boot Nura, and check that the resting voltage rose, as in today's log.
- If it does not say Charging: unplug, full power-off, wait a minute, plug in and enter fastboot again.
- If it still does not: boot the test kernel, read the preflight list, diff against pre.txt, and run the Recovery load. The battery margin of step 1 is for this case. Do not start another charging test until fastboot charges again.

**Recovery, after ANY unexpected restart (panic, watchdog, hang, forced power-off).**
1. Cable out. Boot the test kernel.
2. Read the preflight list into a new file; diff against pre.txt. Expect 1042 and the init-sequence registers (1362, 1365, 1366, 1380, 1653) to differ.
3. `insmod /tmp/qcom_smbx.ko river_arm=1 river_baseline=<the line stored off the phone>`. "DIFFERS" lines are expected here. Probe clears 0x1042.
4. `rmmod qcom_smbx`; every line must say "restored" or "unchanged".
5. Read the list again; it must equal pre.txt as in step 9. Then steps 10 and 11.
Without the stored line the driver refuses to load on its own leftovers, by design.

**12. Records.** Logs through scripts/redact.sh into devices/river/logs/, timeline entry in devices/river/device.md, commit.

**Not in the first test:** charging to full, wall chargers, more than 500 mA input, float above 4.20 V, suspend with the driver loaded as a test, a forced panic or oops.

**Later, supervised.** A separate session with the cable unplugged can force a restart (sysrq-b, sysrq-c) to check the new handlers and to learn what a reset leaves in 0x1042. A further one can charge to termination at 4.20 V and watch for creep.

## Known gaps

- Nothing was run on hardware. The new code in this round (backstop timer, oops notifier, restart and power-off handlers, disable retry, baseline parsing, suspend latch) has only been compiled with W=1 and read through. The first armed load is also the first test of all of it.
- Module link still unverified: no full kernel build, no vmlinux, no modpost. The 10 newly used symbols all have exports; the other 61 were not re-checked.
- A hard hang, a hardware watchdog reset and a forced power-off still run no stop path: 0x1042 = 1 and the driver's register values (0x1653 = 0x00 instead of 0x8f, among others) stay in the PMIC. Whether a PMIC warm reset or Motorola's boot chain clears them is unknown. The baseline parameter gives a way back afterwards, but only if the test kernel can be booted again.
- The lock-free clears (oops, panic, restart) can hang if the oops or panic hit the same CPU inside the regmap spinlock or the SPMI arbiter lock; panic=10 would then not reboot. Untested.
- The oops notifier is my addition, not asked for by the reviews. It fires on any kernel oops, not only one in this driver, and latches. With oops=panic it is redundant with the panic notifier; without it, it is the only thing that acts.
- The driver can not check panic_on_oops itself (symbol not exported, kernel/panic.c:57). It is enforced by the cmdline, the step 2 check and the loop's first line only.
- Backstop timing: the timer is on jiffies and fires river_confirm_s + 5 s after the last confirmation. It does not run while suspended; suspend has its own clear. If timers and the workqueue are both dead, nothing fires.
- The restart and power-off handlers use priority SYS_OFF_PRIO_HIGH + 1. If another driver on river registers the same priority in the same chain, registration fails and the armed load is refused with nothing written. I found no such user for msm8953 but did not check every driver in the config.
- river_baseline is typed by hand. The driver checks the count, the three limit values and the USB suspend bit; a typo in any other byte would be written under the driver's mask at rmmod. The mitigation is procedural: on the first load every line must say 'chip has the same'.
- The leftover detection without a baseline only catches the case where all seven init-sequence registers match the driver's values. A crash followed by something rewriting one of them would not be caught; the plan always passes the baseline.
- One binding per module load: any stop, including a failed or deferred probe after the first write, needs a module reload. If devm_power_supply_register ever deferred, the retry would be refused. Safe direction, may be inconvenient.
- Suspend while charging now latches, stricter than 'no re-enable without a fresh confirmation'. Every suspend with the module loaded does one read of 0x1042 (and a write if the bit is set) and is refused if the bit does not read 0.
- Battery voltage still comes from the gauge's last-ADC-sample register (qcom_qg.c:162-173). A frozen gauge is caught only by the loop's 12-identical-samples rule, not by the driver.
- Temperature protection is software only: a 5 s poll of the gauge's batt-therm reading. Hardware JEITA must be assumed off until 0x1090 is read.
- The trip on charger state PAUSE or DISABLE while enabled is still a guess at what 'error state' means for SMB5. If the chip reports DISABLE for some seconds after 0x1042 is set, the first check latches and the test ends without charging.
- The 0x1107 gate is now 500 mA. If 0x1107 does not follow 0x1370 on river (the ICL-override bit 0x1365 bit 4 is unverified), the driver refuses to charge.
- Interrupt type and polarity registers are restored only when the interrupts are released. LATCHED_CLR and EN_CLR strobes, 0x1341 and 0x1643 can not be restored. The interrupt bits in the save table are hard-coded from pmi632.dtsi:52-59.
- Whether the ADC driver uses its end-of-conversion interrupt (and so writes 0x3114) was not read line by line; the row in hardware_writes is conditional.
- Whether systemd-inhibit exists on the phone and blocks Phosh's suspend is unverified; the image is systemd-based (docs/guides/shell-without-touch.md:43-44) and step 2 checks it read-only. If the phone sleeps anyway, charging stops for good.
- The loop script was not run anywhere. I checked it by reading only; the dry run in step 5 is its first execution.
- The 50 % / 3.80 V minimum in step 1 is my own margin, not derived from a measurement.
- APSD is still re-run up to three times per plug-in. With the input limit fixed at 500 mA, setting PMI632_LOCAL_APSD_RERUN_MAX to 0 would avoid all D+/D- disturbance; left at 3 as required.
- Shared code touched in this round, each a no-op for the other PMIC entries: smb_status_change (:858-931, new tests on `strict`), smb_set_property (:1112), smb_property_is_writable (:1131-1133), smb_set_current_limit (:838), remove, shutdown, suspend. Not runtime-tested on any other PMIC.
- This round is one commit of about 430 added lines; the timer, the notifiers, the retry and the baseline share the stop function. I did not split it or build intermediate states.
- dt_binding_check and dtbs_check were not run by me; the device tree is byte-identical to the reviewed one (same dtb SHA-256).
- Carried over unchanged: no termination handling; 0x1358 and 0x1661 not written for PMI632; usbin_current_scale unverified; the gauge has no power-supplies link to the charger; v4 is a moving target; nothing here is for submission.
- Leftovers, not removed: branch river-charger3 and its worktree registration in src/linux-msm8953; \<SCRATCH>/charger3/ with linux/, build/, patches/, the logs, undef.txt, undef-old.txt, undef-new.txt, the helper files edit1.py, edit3.py, newblock.c, newblock2.c, and 0014.superseded.old (first export of the last patch, before the line-length fix).

## What each review round found

### Round 1, reviewer 1: safe-to-try-with-plan

| Finding | Severity |
| --- | --- |
| A failed SPMI write that should disable charging is not retried, and in the suspend path it is not even latched. The driver then reports charging=0 and stops its 5 s checks while 0x1042 may still be 1. | major |
| After a hard hang, forced power-off or sysrq-b, the next armed load saves the driver's own leftover values as the 'hand-over' state. The real baseline (0x1653 = 0x8f, 0x1362, 0x1365, 0x1366, 0x1380, interrupt type/polarity/enable) is then lost, and neither the driver nor the plan has a way to write it back. | major |
| No restart handler: emergency restarts skip both .shutdown and the panic notifier, so 0x1042 stays 1. Requirement F asked for a reboot notifier; the report dropped it as a duplicate of .shutdown, which is only true for orderly reboots. | major |
| hardware_writes: the 'when' of the interrupt-controller rows is incomplete. System suspend masks the three non-wake interrupts and resume unmasks them, which writes EN_CLR and then LATCHED_CLR + EN_SET. | minor |
| The effective-input-limit check allows up to 1 A although the first-test cap is 500 mA. | minor |
| The restore after a failed disable proceeds without knowing charging is off. | minor |
| 'Latched until module reload' is not strictly true: an unbind/bind through sysfs creates a new chip structure and clears the latch. | minor |
| Register errors in the status work do not trip. | minor |
| Userspace can write current_max down to 0, which writes 0x00 to 0x1370. | minor |

### Round 1, reviewer 2: needs-fixes-first

| Blocker | Fix |
| --- | --- |
| The dead-man switch, the safety trips, every stop path and the on-phone loop all hang on one mutex (local_lock), and the test kernel does not panic on an oops. If any thread oopses while holding that lock, charging stays enabled and nothing automatic can stop it. Only pulling the cable works, and the plan gives the person no cue for this case. | Plan, mandatory: - Add `oops=panic` to the test cmdline next to panic=10 (kernel/panic.c:1236, early_param "oops"). Any oops then goes through the panic notifier (:1530-1539, lockless regmap write) and reboots. - Check `cat /proc/sys/kernel/panic_on_oops` = 1 in step 2. - Add to the person's abort list: the loop log has not advanced for 15 s, or any "Oops" / "Unable to handle" in dmesg. Then pull the cable first.  Code, recommended in the same round: a backstop that does not take local_lock. - A timer_list re-armed by each confirmation to river_confirm_s + 5 s. - Its callback clears 0x1042 bit 0 with regmap_update_bits (atomic-safe: fast_io regmap, drivers/mfd/qcom-spmi-pmic.c:251) and sets an atomic "latched" flag that the store checks. - smb_shutdown should clear 0x1042 the same lockless way before it takes the mutex. |
| A crash or hard hang while the module is loaded leaves the PMIC changed, and nothing can put the hand-over values back. That is the state in which Motorola's fastboot, today the only way to charge, may no longer charge. The plan has no recovery, and its one "repair" step cannot work. | Code: a load-time parameter, for example `river_baseline=<25 hex bytes in save-table order>`. - When given, the driver logs live value against baseline for each register and uses the baseline as local_saved[].val. - It refuses to load if the count is wrong, or if 0x1070, 0x1061 or 0x1370 in the baseline differ from the dts limits. - A following rmmod then writes the true hand-over values back and reports restored / MISMATCH.  Plan: - Step 3 produces that parameter string from /tmp/pre.txt and stores it off the phone before the module is loaded. - New recovery step after any unexpected restart: cable out, boot the test kernel, read the list, `insmod ... river_arm=1 river_baseline=...`, rmmod, diff against pre.txt. - Delete "reload armed and rmmod once more" from step 9. Replace it with: record the difference, do not reload without the baseline, orderly power-off, then check Motorola's fastboot. - Add what to do if step 11 does not show "Battery OK (Charging)": full power-off and retry, and how much charge must be in the battery before the test starts so the phone is not stranded.  If Alexander prefers to accept this residual risk for a 10-minute test instead of the code change, the plan must say so explicitly. |

| Finding | Severity |
| --- | --- |
| The loop start command cannot be run exactly as written: sudo is put in the background and cannot ask for its PIN, and survival of an SSH drop is unverified. | major |
| The plan's claim that nothing re-enables charging after a suspend is wrong for the plan itself: the loop re-enables it on resume. | major |
| Keeping the phone awake depends on a command not yet verified to exist on Nura. | minor |
| Not every regmap error trips: write errors in the status work are ignored. | minor |
| A latched trip can be cleared without reloading the module, by unbind and bind through sysfs. | minor |
| A stale gauge voltage is not detected by the driver or by the loop. | minor |
| The effective input limit gate is 1 A while the first-test cap is 500 mA. | minor |

### Round 2, reviewer 1: safe-to-try-with-plan

| Finding | Severity |
| --- | --- |
| A wrong river_baseline is not refused on a first load, and the plan's reaction to it writes the wrong values into the PMIC. With a baseline, the driver only logs "DIFFERS" and carries on; the following rmmod then writes the baseline bytes under the driver's masks and reports them as "restored". | major |
| The baseline is optional in the code. A load without it takes whatever the chip holds as the hand-over state, and the leftover test only catches the case where all seven init-sequence registers match. | minor |
| The last stop of a binding (rmmod, shutdown, failed probe) does not retry a disable that failed its three tries. The driver then goes away with 0x1042 possibly still 1 and the three limit registers not restored. | minor |
| After a crash the four PMIC interrupt enables stay set (0x1215 bit 2, 0x1315 bits 4 and 7, 0x1615 bit 1), and the kernel does not clear them by itself. The report does not list this as part of what a crash leaves. | minor |
| hardware_writes is complete for PMIC registers. Two small omissions on the SoC side and one hardware side effect are not mentioned. | minor |
| There is still no hardware dead-man. The init sequence clears 'watchdog bite disables charging' and leaves the charger watchdog off, so a hard hang with 0x1042 = 1 is stopped only by the person pulling the cable. | minor |
| One backported upstream commit carries an 'Assisted-by: OpenCode:gpt-5.6-sol' trailer from its original author. | minor |

### Round 2, reviewer 2: needs-fixes-first

| Blocker | Fix |
| --- | --- |
| A wrong river_baseline is written into the PMIC by the plan's own abort action. The driver only warns when the baseline differs from the chip, carries on with the init writes, and every stop (including the rmmod that step 4 prescribes on a DIFFERS line) writes the baseline under the driver's masks. In Recovery, DIFFERS lines are expected, so a wrong line cannot be detected at all. | Plan only, no rebuild: do the FIRST load without river_baseline (insmod /tmp/qcom_smbx.ko river_arm=1). The code then uses the chip's own values (:1194) and refuses its own leftovers (:1253-1255). Compare the driver's line 'a stop will restore: river_baseline=...' (:1292) byte for byte with the line built from pre.txt; if they differ, rmmod (restores the chip's own values) and stop. Store the driver-printed line off the phone and use only that line for Recovery. Optional code hardening: refuse before any write when a baseline differs from the chip in a masked bit unless a second load-time parameter (e.g. river_recover=1) is given. |
| The Recovery procedure cannot be carried out as written. Step 1 says 'Cable out. Boot the test kernel', but the test kernel exists only as a RAM boot through lk2nd, which needs the USB cable. This is the path for the case where 0x1042 may still be 1 and 0x1653 is 0x00, and it is the only way back to the hand-over state if Motorola's fastboot stops charging. | Rewrite Recovery steps 1-3: cable out while idle; plug in only for the fastboot boot command; say plainly that the PMIC may charge at 4.20 V / 500 mA input during that window (about a minute) and that someone watches the phone; unplug as soon as SSH over Wi-Fi answers; read 1042 first, then the list; do the recovery load and rmmod with the cable out (probe needs no USB input; -ENOLINK only refuses a confirmation, :1526-1527). Add the same note to step 11's last fallback. |

| Finding | Severity |
| --- | --- |
| The lock-free clears on panic and restart can hang in more cases than the report says. It names only the same CPU being inside the regmap or SPMI lock; a different CPU stopped by the panic while holding either lock has the same effect. Nothing then reboots the phone. | major |
| The phone is only kept awake while the loop runs. Between the armed load (step 4) and the loop start, and from the loop's end to rmmod, the module is loaded with the init values in the PMIC (0x1653 = 0x00) and Phosh may suspend the phone and drop the SSH session. | major |
| The loop's upper current limit (1.2 A) can never fire with a 500 mA input limit, so the loop does not detect an input limit that is not honoured. | minor |
| The driver's overvoltage trip cannot see a frozen gauge; only the loop's 12-identical-samples rule can, after 60 s. | minor |
| A dead-man expiry, a pulled cable and 'echo 0' are pauses, not latches: any later root write of 1 charges again while the module stays loaded. | minor |
| Small plan polish: stop() and the final line of the loop should also print register 1042, and 'pkill -f charge-loop' must be run from the root shell, not as 'sudo pkill -f ...' (the pattern matches the sudo command itself). | minor |
| Review leftovers, nothing removed. No branch or worktree created; the build worktree is unchanged (git status empty). | minor |
