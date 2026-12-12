# River: kernel prototypes and their reviews (2026-12-10)

Local test work, not text or code for submission. Four workstreams on branches of the kernel
clone (`src/linux-msm8953`, git-ignored): each was built by one pass and then reviewed by a
second pass told to find what is wrong or unsafe. **Nothing here has run on the phone.** Read the
review under each report before using anything. Patch sets: `src/patches/river-<name>/`.
Paths under `<SCRATCH>` were working copies and may be gone.

| Workstream | Branch | Verdicts |
| --- | --- | --- |
| Charger driver for the PMI632 | `river-charger` | safe-to-try-with-plan, needs-fixes-first, needs-fixes-first |
| RPM sleep statistics and why s2idle is shallow | `river-sleep` | needs-fixes-first |
| HX83112A touch following the panel | `river-touch` | safe-to-try-with-plan |
| Fuel gauge following the current between OCV points | `river-gauge` | safe-to-try-with-plan |

## Charger driver for the PMI632 (first round; superseded by the fix round below when recorded)

### Report

Branch river-charger (10 commits on river-custom) compiles: drivers/power/supply builds for arm64 with river's config + CONFIG_CHARGER_QCOM_SMB2=m and W=1 with no warning in qcom_smbx.c or power_supply_core.c, and the river dtb builds with W=1 without warnings. Not done: no full kernel build, the .ko was not linked (single-module modpost fails without a vmlinux symbol table, as expected), no dtbs_check (dt-validate is not installed), nothing run on the phone. The phone was not contacted; nothing under the repo was changed except the new branch and worktree registration in the git-ignored kernel clone.

**Backports.** All seven prerequisites applied with `git am` cleanly, no conflicts, original author and subject kept, "(cherry picked from commit ...)" added: c01b2be3845f, c1eb5905fdce, 2f0dec120078, 68f645192f64, 2a26d260e72a, a2d7dc538da2, 2548e4fa576a. SMB5 v4 2/2: qcom_smbx.c applied unchanged; only the Kconfig hunk was applied by hand (context line above CHARGER_QCOM_SMB2 differs in 7.1.3; the text change is identical, noted in the commit message). No further compile-time dependency turned up.

**How v4 describes a PMIC.** One `struct smb_match_data` per compatible: generation, init sequence table, float min/max/step, fast-charge max/step, input-limit max/step, ICL status register, current-sense scale (qcom_smbx.c:451-473, entries at :1428-1474). The probe suspends USB input and disables charging, runs the init table, then the power-supply `.init` callback programs float, fast-charge and input current and only then enables charging (:1016-1213, :1636-1803).

**Local PMI632 entry (commit c9c6f88a5cc8), compatible qcom,pmi632-charger.**
- Encodings verified against downstream smb5_pmi632_params (\<SCRATCH>/charger/ds/qpnp-smb5.c:34-69): float 3.6 V + 10 mV/step, FCC and ICL 50 mA/step, ICL status 0x1107 instead of 0x1108.
- Ceilings fixed in code with static_asserts: float 4,400,000 uV, FCC 1,500,000 uA (higher is clamped), input 1,000,000 uA (also for the per-charger-type setting and userspace writes).
- Before the first register write the battery node is checked: missing, not simple-battery, no voltage, or any of constant-charge-voltage-max / voltage-max-design above 4.40 V refuses the probe (:1575-1616, called at :1686).
- Float, FCC and ICL registers are read back (regmap has no cache: drivers/mfd/qcom-spmi-pmic.c:247-252); a mismatch fails before charging is enabled and the float register gets its previous value back (:1097-1111, :1157-1170).
- Additions beyond the brief, for safety: a failed probe never re-enables charging; rmmod/unbind and shutdown disable charging (0x1042 bit 0 = 0), so `rmmod qcom_smbx` is the stop command.
- Init sequence differs from v4's SMB5 one in four places, each from downstream: 0x1358 and 0x1661 are not written (not defined in smb5-reg.h); the 0x1653 write is limited to downstream-defined bits (mask 0x8f); 0x1365 bit 4 (ICL override after APSD) is SET, not cleared; 0x1380 gets downstream's PMI632 value (no suspend on collapse; qpnp-smb5.c:2204-2212).

**Decision for Alexander: the ICL override.** I set 0x1365 bit 4 where v4 clears it. Downstream sets it for Type-C in high-current mode and treats the input limit as unbounded by software without it (smb5-lib.c:1040-1058, :1110-1112), so without it the 1 A clamp in 0x1370 might not be what the hardware applies. The hardware behaviour is unverified either way; the test plan checks it by reading 0x1107 right after probe. Reverting to v4's value is a one-line change in smb5_pmi632_init_seq.

**Device tree (commit bf3d7e3b4779).** charger@1000 in pmi632.dtsi (disabled), enabled in river's dts with monitored-battery. The driver takes its float voltage from constant-charge-voltage-max-microvolt if present, else from voltage-max-design-microvolt (qcom_smbx.c:1034-1044). The battery node now has constant-charge-voltage-max-microvolt = 4200000 and constant-charge-current-max-microamp = 1000000 (was 1500000); voltage-max-design stays 4400000 and is the only one the gauge uses (qcom_qg.c:419, :543). Result for the first test: 0x1070 = 0x3c (4.20 V), 0x1061 = 0x14 (1 A), 0x1370 = 0x0a (500 mA), the same values the chip holds today. Decompiled dtb confirms 0x401640 / 0xf4240 / 0x432380.

**Main safety finding from downstream.** Motorola's driver carries a PMI632-only charge-termination workaround because after termination the battery can keep being charged unintentionally ("to prevent overcharging", smb5-lib.c:3010-3016, :4631-4642). Mainline has nothing like it. That is the reason to stay at 4.20 V (200 mV under the cell maximum) and never leave the phone on this driver unattended.

Files are in \<SCRATCH>/charger:
- patches/ (0001-0010)
- linux/ (worktree)
- build/ (O= dir, river dtb at build/arch/arm64/boot/dts/qcom/sdm632-motorola-river.dtb, SHA-256 7b8ed779...33ed)
- up/ (downloaded upstream patches)
- build1.log, build2.log, build3.log, dtb.log, ko.log, prep.log

Commits:

- `2c8367750fb8` (backport) power: supply: qcom_smbx: Remove redundant dev_err()/dev_err_probe()
- `7322bf990e8d` (backport) power: supply: Add registration init callback
- `eb7bb6a3b266` (backport) power: supply: qcom_smbx: include base when petting watchdog
- `259733174422` (backport) power: supply: qcom_smbx: test battery health status bits
- `b444e4be1e1a` (backport) power: supply: qcom_smbx: fix float voltage selector
- `a50c6fc60f09` (backport) power: supply: qcom_smbx: validate battery float voltage
- `77bbe6e82d59` (backport) power: supply: qcom_smbx: notify battery overvoltage recovery
- `8faa66f27b4f` (series) power: supply: qcom_smbx: add SMB5 support
- `c9c6f88a5cc8` (local) LOCAL TEST ONLY: power: supply: qcom_smbx: PMI632 entry for river
- `bf3d7e3b4779` (local) LOCAL TEST ONLY: river: PMI632 charger node, first test at 4.20 V / 1 A

Build evidence:

Environment: export PATH=/usr/bin:$PATH; config = src/config-7.1.3-msm8953 + scripts/config -m CHARGER_QCOM_SMB2 -m BATTERY_QCOM_QG -m LEDS_QCOM_FLASH, then olddefconfig (.config has CONFIG_CHARGER_QCOM_SMB2=m at line 3151). O=\<SCRATCH>/charger/build.

1. modules_prepare: rc=0 (prep.log), last lines:
  OBJCOPY arch/arm64/kernel/vdso32/vdso.so
  LDS scripts/module.lds

2. After the 7 backports + v4 2/2 (before local commits): `make ARCH=arm64 LLVM=1 O=$B W=1 drivers/power/supply/` rc=0 (build1.log). "CC [M] drivers/power/supply/qcom_smbx.o" with no diagnostic. The only compiler warning in the directory is the pre-existing qcom-smbchg.c:1126 -Wuninitialized (already in Nura's tree per the test-kernel log) plus kernel-doc notes for that same file. Last lines:
  AR drivers/power/supply/built-in.a
  make[1]: Leaving directory '.../charger/build'

3. Final committed tree (HEAD bf3d7e3b4779), qcom_smbx.c and power_supply_core.c touched to force a rebuild: same command, rc=0 (build3.log), complete compiler output:
  CC drivers/power/supply/power_supply_core.o
  CC [M] drivers/power/supply/qcom_smbx.o
  AR drivers/power/supply/built-in.a
No warning, no error.

4. dtb: `make ARCH=arm64 LLVM=1 O=$B W=1 qcom/sdm632-motorola-river.dtb` rc=0 (dtb.log), complete output:
  DTC arch/arm64/boot/dts/qcom/sdm632-motorola-river.dtb
No warning.

5. checkpatch on the local driver diff: 0 errors, 1 warning (binding and driver in one patch; intended for a local commit).

NOT passed / not run:
- `make ... drivers/power/supply/qcom_smbx.ko` rc=2 (ko.log): modpost "ERROR: modpost: "fwnode_find_reference" [drivers/power/supply/qcom_smbx.ko] undefined!" and 34 similar. This is because no vmlinux/Module.symvers exists without a full build, not a code fault: I checked that all 43 undefined symbols of qcom_smbx.o have an EXPORT_SYMBOL in the tree (4 not matched by my grep are _dev_err/_dev_info/_dev_warn, exported through a macro, and __this_module, generated by modpost). The module link is therefore unverified until a full build.
- No full kernel build, no dt_binding_check / dtbs_check (dt-validate not installed), no runtime test.

### Hardware accesses the code performs

| Register | Value | When | Source | Risk |
| --- | --- | --- | --- | --- |
| 0x1340 USBIN_CMD_IL, bit 0 (USBIN_SUSPEND) | bit 0 = 1 (today 0x00 -> 0x01) | Probe, first write, after the battery pre-check passed | qcom_smbx.c:1720-1722 (smb_probe) | USB input is suspended for the rest of the setup (until the last probe write): the phone runs on battery alone. Battery must not be near empty. If the kernel dies in this window the input may stay suspended. |
| 0x1042 CHARGING_ENABLE_CMD, bit 0 | bit 0 = 0 (today already 0x00, so regmap sends no bus write) | Probe, second step | qcom_smbx.c:1727-1729 (smb_probe) | None on river today (no change). Would stop charging if a bootloader had left it on. |
| 0x1362 USBIN_OPTIONS_1_CFG, mask 0x6c (bits 6,5,3,2) | 0x08 in the mask: HVDCP auth off, HVDCP autonomous off, BC1.2 source detect on, HVDCP off. Current value on river not read yet. | Probe, init sequence entry 0 | qcom_smbx.c:1292-1296 (smb5_pmi632_init_seq), written at :1509 (smb_init_hw) | Input stays at 5 V (no QC negotiation). Downstream writes bit 6 = 1 instead of 0 (qpnp-smb5.c:2056-2058); irrelevant with HVDCP off. Persists after rmmod. |
| 0x1366 USBIN_ICL_OPTIONS, mask 0x01 (USBIN_MODE_CHG) | bit 0 = 1 (high-current mode: limit taken from 0x1370). Current value not read yet. | Probe, init sequence entry 1 | qcom_smbx.c:1298-1300, written at :1509 | Makes 0x1370 the input limit source instead of the USB 100/500 mA mode bits. Persists after rmmod. |
| 0x1342 CMD_ICL_OVERRIDE, mask 0x01 | bit 0 = 0. Current value not read yet. | Probe, init sequence entry 2 | qcom_smbx.c:1301-1303, written at :1509 | Low. Motorola's driver sets this bit in one case (smb5-lib.c:5481-5486); clearing it is what v4 does. |
| 0x1365 USBIN_LOAD_CFG, mask 0x10 (ICL_OVERRIDE_AFTER_APSD) | bit 4 = 1. Current value not read yet. DEVIATION from v4, which writes 0. | Probe, init sequence entry 3 | qcom_smbx.c:1304-1306, written at :1509 | Intended to make the 0x1370 limit (max 1 A in this build) binding on Type-C, as downstream does (smb5-lib.c:1056-1058, :1070). Hardware semantics unverified: check 0x1107 after probe. Persists after rmmod. |
| 0x1653 SNARL_BARK_BITE_WD_CFG, mask 0x8f (bit 7, bits 3:0) | 0x00 in the mask (today 0x8f -> 0x00) | Probe, init sequence entry 4 | qcom_smbx.c:1308-1311, written at :1509 | Clears 'watchdog bite disables charging' and the bark/bite timeouts. The watchdog timer is off (0x1651 = 0), so no effect now; downstream also clears bit 7 (qpnp-smb5.c:2242-2252). Persists after rmmod; whether Motorola's bootloader rewrites it is unknown. |
| 0x1651 WD_CFG, mask 0xc2 (bits 7,6,1) | 0x00 in the mask (today already 0x00, so no bus write) | Probe, init sequence entry 5 | qcom_smbx.c:1312-1315, written at :1509 | None on river today (no change). |
| 0x1380 USBIN_AICL_OPTIONS_CFG, mask 0x9c (bits 7,4,3,2) | 0x14 in the mask: AICL on, periodic rerun on, AICL ADC off, no suspend on collapse. Current value not read yet. | Probe, init sequence entry 6 (last) | qcom_smbx.c:1316-1320, written at :1509 | Same value Motorola's driver writes on PMI632 (qpnp-smb5.c:2204-2212). v4 would set bit 7 as well. Persists after rmmod. |
| 0x1070 FLOAT_VOLTAGE_CFG, mask 0xff | 0x3c = 4.20 V (today already 0x3c, so no bus write; written if the chip holds anything else). Read back afterwards; must be 0x3c. | Probe, inside devm_power_supply_register (.init callback), charging still disabled | qcom_smbx.c:1087-1090 (write), :1098-1100 (read-back) in smb_power_supply_init | The critical register. Code ceiling 4.40 V = 0x50 (:1062-1070, pre-check :1575-1616). A wrong encoding here is what PR #239 got wrong. |
| 0x1070 FLOAT_VOLTAGE_CFG (conditional restore) | the value read before programming (today 0x3c) | Only if the read-back after programming differs from 0x3c; the probe then fails and charging is not enabled | qcom_smbx.c:1106-1108 | Best-effort restore on a chip that just misbehaved; the result is not checked. Charging stays disabled. |
| 0x1061 FAST_CHARGE_CURRENT_CFG, mask 0xff | 0x14 = 1000 mA (today already 0x14, so no bus write). Read back; must be 0x14. | Probe, .init callback, charging still disabled | qcom_smbx.c:1140-1143 (write), :1158-1160 (read-back) | Code ceiling 1.5 A = 0x1e whatever the dts says (:1122-1128). |
| 0x1370 USBIN_CURRENT_LIMIT_CFG, whole byte | 0x0a = 500 mA (always written, same value as today). Read back; must be 0x0a. | Probe, .init callback, charging still disabled | qcom_smbx.c:693-694 (smb_set_current_limit) called from :1150; read-back :1164-1167 | None (unchanged value). |
| 0x1042 CHARGING_ENABLE_CMD, bit 0 | bit 0 = 1 (today 0x00 -> 0x01) | Probe, end of the .init callback, only after all limits were programmed and read back | qcom_smbx.c:1197-1200 | THIS STARTS CHARGING (once USB is unsuspended by the next write). From here the PMIC charges on its own at 4.20 V / 1 A / 500 mA input, also if the kernel hangs. Stays enabled until rmmod, shutdown or a bootloader resets it. |
| 0x1340 USBIN_CMD_IL, bit 0 | bit 0 = 0 (0x01 -> 0x00) | Probe, last write of the .init callback | qcom_smbx.c:1205-1207 | USB input back on. If this write fails the probe fails and the restore below runs. |
| 0x1042 bit 0 and 0x1340 bit 0 (failure path) | 0x1042 bit 0 = 0 (forced for this entry); 0x1340 bit 0 = value before probe (today 0) | Only if the probe fails after the first write (init sequence error, battery info error, read-back mismatch, IRQ request failure) | qcom_smbx.c:1548-1560 (smb_restore_charge_state), forced to 0 at :1704-1710 area (initial_charge_enable reset for local_strict) | Leaves charging disabled and USB as before. Does NOT undo the init-sequence writes or the limit registers. |
| 0x1341 CMD_APSD, bit 0 (APSD_RERUN) | bit 0 = 1 | Status work (runs at the end of probe and 1.5 s after every plug/unplug interrupt), only if USB is present and 0x1307 bit 0 (APSD done) is still clear after 3 tries; repeats every second until APSD completes | qcom_smbx.c:724-725 (smb_status_change_work) | Re-runs charger-type detection on D+/D-. May interrupt USB networking, possibly repeatedly. No battery risk. Use Wi-Fi SSH. |
| 0x1370 USBIN_CURRENT_LIMIT_CFG, whole byte | 0x0a (500 mA) for SDP or unknown type; 0x14 (1000 mA, clamped from 1.5 A) for CDP or DCP | Status work: end of probe and 1.5 s after each plug interrupt while USB is present. Nothing is written on unplug. | qcom_smbx.c:745-748, write at :693-694 | Never above 1 A (min() at :746, check at :685-690). After a wall-charger session the 1 A value stays until 1.5 s after the next plug. |
| 0x1340 USBIN_CMD_IL, bit 0 | 1 when 0 is written to the sysfs file, 0 for any other number | Userspace writes /sys/class/power_supply/pmi632-charger/status | qcom_smbx.c:908-909 (smb_set_property) | Writing 0 suspends USB input: phone runs on battery with the cable in. Usable as a stop. |
| 0x1370 USBIN_CURRENT_LIMIT_CFG, whole byte | value / 50000; anything above 1,000,000 uA is rejected with -EINVAL | Userspace writes /sys/class/power_supply/pmi632-charger/current_max (upower and Phosh do not do this on their own; unverified) | qcom_smbx.c:911, :685-694 | Bounded at 1 A. The next plug event overwrites it. |
| 0x1643 BARK_BITE_WDOG_PET, whole byte | 0x01 | wdog-bark interrupt only. Not expected: the watchdog timer is off and the bark interrupt enable is cleared. | qcom_smbx.c:979-980 (smb_handle_wdog_bark) | None (pets a watchdog that is not running). |
| 0x1042 CHARGING_ENABLE_CMD, bit 0 | bit 0 = 0 | rmmod / unbind (devm action, runs first) and system shutdown or reboot (platform .shutdown). The bat-ov, usb-plugin and usbin-icl-change interrupt handlers write nothing. | qcom_smbx.c:1627-1629 (smb_local_stop_charging), registered at :1793-1795, shutdown hook :1805-1811 | Returns the charger to today's hand-over state (disabled). Not run on a kernel panic or forced power-off: charging then continues in hardware until the bootloader takes over. |

### Test plan (as proposed; see the reviews)

Every step that loads the module or boots the test kernel needs Alexander's yes in chat; register reads over SSH are read-only. Nothing here is flashed.

**0. Build (desktop).** A full kernel is needed, not just the module: c1eb5905fdce changes `struct power_supply_desc` in the built-in power-supply core, so Image, dtb and all modules must come from the same river-charger build (new LOCALVERSION, e.g. -river2, CHARGER_QCOM_SMB2=m). Boot image with scripts/river-ramboot-image.sh as in docs/guides/custom-kernel.md section 5. Copying the new module folder to the phone is a write and needs its own yes.

**1. Preconditions.**
- Verified backup exists (lab safety rule).
- Battery resting voltage about 3.70-3.95 V. Not near empty: the probe suspends USB input briefly. Not near 4.2 V: the phone is charging in Motorola's fastboot right now, and with inhibit enabled (0x1051 bit 0 = 1) a battery within 50-300 mV of the 4.20 V float may simply not charge, or flag battery overvoltage. Discharge first if needed.
- Battery 15-35 degC, phone on a hard non-flammable surface, in sight for the whole test.
- Power source: a PC USB 2.0 port only. No wall charger, no USB-C 3 A source.
- SSH over Wi-Fi as the control channel, so that pulling the USB cable (the emergency stop) or a USB network glitch does not cut the session.

**2. Boot.** RAM boot through lk2nd with Nura's cmdline plus `panic=10 modprobe.blacklist=qcom_smbx`. Check `lsmod | grep smbx` is empty and qcom_qg and qcom_spmi_adc5 are loaded.

**3. Read before loading (read-only, as root).**
`for r in 1006 1007 100d 1042 1051 1061 1070 1072 1106 1107 1108 110b 1307 1308 1310 1340 1342 1362 1365 1366 1370 1380 1610 1651 1653; do dd if=/sys/kernel/debug/regmap/0-02/registers bs=9 skip=$((0x$r)) count=1 2>/dev/null; done`
- Expected from today's log: 1006 = x7 (bits 2:0 = 7), 1042 = 00, 1061 = 14, 1070 = 3c, 1340 = 00, 1370 = 0a, 1651 = 00, 1653 = 8f.
- Write down 1342, 1362, 1365, 1366, 1380 and 1653: the driver changes them and they are the reference for "after reboot".
- Do not read 0x4809 (fuel gauge STATUS2, probably clear-on-read).
- Gauge: `cat /sys/class/power_supply/qcom-qg/{voltage_now,current_now,temp,health}`; current should be about 0 with USB in.
- Stop here if 1070 is above 0x50 or anything is far from today's values; reassess first.

**4. Load (needs the yes; this is the write).** `dmesg -w` in a second terminal, then `modprobe qcom_smbx`.
- Expected: "Generation SMB5", then "charge limits: float=4200000 uV fast=1000000 uA input=500000 uA".
- Any "charger not touched", "reads back" or probe error means the driver refused or backed out: read the registers and stop.

**5. Within 10 seconds after probe, read again.** Required:
- 1070 = 3c
- 1061 = 14
- 1370 = 0a (14 only if the port was detected as CDP/DCP)
- 1042 = 01, 1340 = 00
- 1107 (effective input limit) at or below 14, expected 0a
- 1007 bit 1 = 0 (no battery overvoltage)
- 100d bits 5:2 = 0 (no temperature limit)
- 1653 = 00, 1651 = 00
- 1006 bits 2:0: 1-4 = charging (expected 3 full-on), 0 = inhibited (battery too close to 4.2 V), 5 = terminated, 7 = still disabled.
If 1070 is not 3c, or 1061, 1370 or 1107 is above 14: stop at once (step 7).

**6. Every minute for 10 minutes, log with a timestamp:**
- qcom-qg voltage_now, current_now, temp, health
- registers 1006, 1070, 1007, 100d, 1107
- ADC chg_temp and die_temp
- `cat /sys/class/power_supply/pmi632-charger/{status,health,online,current_max}`
Expected: current_now positive, roughly +100 to +550 mA on a 500 mA port; voltage rising slowly, well under 4.20 V; temperature rising by a few degrees at most.

Abort limits (any one):
- voltage_now above 4,250,000 uV
- current_now above 1,200,000 uA
- gauge temp above 400 (40.0 degC), or more than 8 degC above the start
- chg_temp or die_temp above 60 degC
- 1070 not 3c
- 1007 bit 1 set, health not Good, or "battery overvoltage" / SPMI or regmap errors in dmesg
- phone warm to the touch, or anything unexplained.

**7. How to stop, in this order.**
1. `rmmod qcom_smbx`: dmesg says "charging disabled"; confirm 1042 = 00, 1006 bits 2:0 = 7, gauge current about 0.
2. If rmmod fails: `echo 0 > /sys/class/power_supply/pmi632-charger/status` (suspends USB input, 1340 = 01).
3. Pull the USB cable. Always works; the Wi-Fi session stays.
4. Last resort: hold Power 10-15 s. Today the bootloader handed over with charging disabled, but that is not guaranteed.
End the first test after the 10 minutes with step 1 even if all is well, then repeat the full register read of step 3.

**8. After reboot into Nura's own kernel** (plain reboot; if it lands in Motorola's fastboot, `fastboot reboot` from Alexander's terminal).
- Repeat the register read of step 3 and compare with the "before" list.
- Expected, unverified: 1042 = 00 and 1006 = x7 again. Whether 1362, 1365, 1366, 1380 and 1653 keep the driver's values or return to the old ones is the open question; record it.
- If 1042 = 01 under Nura's kernel, the PMIC is charging without a driver at whatever 1070 holds: unplug and decide.
- Gauge current with USB in should be about 0.
- One visit to Motorola's fastboot to confirm it still shows "Battery OK (Charging)".
- Log to devices/river/logs/ (through scripts/redact.sh) and add the timeline entry in devices/river/device.md.

**9. Not in the first test.** Charging to full, wall chargers, leaving it unattended, raising the float to 4.40 V. A second supervised session can charge to termination at 4.20 V, watching for taper (1006 = x4) then terminate (x5) and then 30 minutes more for voltage creep above 4.25 V, because the downstream termination workaround is missing.

### Open issues

- Module link not verified: no full kernel build was run. The single-module .ko build fails at modpost without a vmlinux symbol table (ko.log). All undefined symbols have exports in the tree, so a full build is expected to link, but that is unverified.
- A complete new kernel + modules build is required for the test: c1eb5905fdce changes struct power_supply_desc in the built-in core (include/linux/power_supply.h), so river1 modules must not be mixed with it.
- dt_binding_check / dtbs_check not run (dt-validate not installed). The local binding line for qcom,pmi632-charger and the node are unvalidated against the schema; the dtb itself builds with W=1 without warnings.
- 0x1358 (USBIN_TYPE_C_CFG) and 0x1661 (AICL_RERUN_TIME_CFG) are skipped for PMI632 because Motorola's smb5-reg.h does not define them. Whether BC1.2 detection start and the AICL rerun time then behave as on PM8150B is unverified.
- Current values of 0x1342, 0x1362, 0x1365, 0x1366 and 0x1380 on river are unknown (not in today's dump). The driver changes them; read them before the test (test plan step 3).
- ICL override (0x1365 bit 4) is set, deviating from v4, on the strength of downstream code only. Whether the hardware then applies 0x1370 as the input limit on river's Type-C port is unverified; 0x1107 after probe is the check. Without it the 1 A input ceiling may not be what the hardware enforces.
- No charge-termination handling: Motorola's driver has a PMI632-only workaround against continued charging after termination (smb5-lib.c:3010-3016, 4631-4642). Mainline has none. Do not raise the float to 4.40 V or leave the phone unattended until termination has been observed and understood.
- Termination and recharge configuration is left as the chip holds it: 0x1051 = 0x2d (inhibit on, VBAT-based recharge; bits 3 and 5 are not defined in the downstream SMB5 header), 0x1072 unread, hardware termination current unknown.
- No JEITA handling in the driver; the hardware JEITA thresholds in the PMIC are unknown. Temperature protection in the test is the manual abort limit.
- Charger inhibit may prevent the test from showing anything if the battery is close to 4.20 V after the current fastboot charge (which may go up to 4.40 V; unverified what Motorola's bootloader charges to). A battery above the 4.20 V float may also raise the battery-overvoltage flag.
- The status work re-runs APSD every second while detection is not done (qcom_smbx.c:718-730). On a PC port this may drop USB networking repeatedly; untested on river. I did not add a retry limit.
- usbin_current_scale = 5 is copied from PM8150B and unverified for PMI632; only the reported current_now of the charger is affected.
- Persistence: the init-sequence writes and 0x1653 (0x8f -> 0x00) are not undone on rmmod or shutdown, only charging is disabled. Whether they survive a reboot and whether Motorola's fastboot charging depends on any of them is unverified (test plan step 8).
- v4's failure path restores only charge enable and USB suspend, not the init-sequence registers or the limit registers.
- Two small changes touch code shared by all PMIC entries: the min() clamp in the status work (no effect for the others, their ICL maxima are 4.8 A and 5 A) and the platform .shutdown hook (does nothing unless local_strict).
- 0x1007 reads 0x08 today; bit 3 has no definition in the downstream SMB5 header. The driver only tests bit 1 (battery overvoltage).
- Coexistence with the already enabled qcom_pmic_typec (0x1500) and pmi632_vbus regulator (0x1100) is untested; the charger only reads 0x1107 and 0x110B in that block. OTG while the charger driver is loaded is untested.
- River's fuel-gauge node still has no power-supplies link to the charger, so qcom-qg keeps reporting Discharging; I left it out to change one thing at a time.
- Upstream order of c01b2be3845f and c1eb5905fdce relative to each other was taken from author dates (both are in v7.3 and touch different files); the exact mainline commit order is unverified.
- v4 is a moving target (v5 announced with a second reg entry); this branch will not match what is eventually merged. Nothing here is for submission.
- Leftovers, not removed: branch river-charger and its worktree registration in src/linux-msm8953; \<SCRATCH>/charger/ with linux/, build/, patches/, up/, logs, cur.diff, undef.txt and Kconfig.rej.leftover (the rejected Kconfig hunk, moved out of the tree).

### Review 1: safe-to-try-with-plan

| Finding | Severity | Evidence |
| --- | --- | --- |
| No temperature protection can be assumed while this driver charges. Motorola's driver does JEITA in software and switches the hardware JEITA off; mainline does neither, and the test plan never reads the JEITA register. | major | Downstream: ds/pmi632.dtsi:320 (qcom,sw-jeita-enable); ds/smb5-lib.c:6787-6789 writes JEITA_EN_CFG (0x1090) mask 0x3F = 0 ("Turn Jeita OFF"); ds/sdm632-river-common-overlay.dtsi qcom,mmi-temp-zones are software zones. qcom_smbx.c has no write to 0x1090 and no temperature logic (only reads 0x100D at :804). What 0x1090 and the hard hot/cold thresholds hold on river today is unverified (not in devices/river/logs/2026-12-10-charging-and-sleep.txt:23-41). Plan amendment: add 0x1090, 0x1060 (pre-charge current) and 0x1072 to the step 3 read list; keep the 15-35 degC start window and the 40 degC abort as the only protection. |
| Charger-type detection (APSD) is re-run every second with no retry limit and without the D+/D- hand-off Motorola's driver does first. On a PC port this can break the USB link repeatedly, and a misdetection as float/DCP raises the input limit to 1 A on a 500 mA port. | major | qcom_smbx.c:723-729 (APSD_RERUN to 0x1341, reschedule 1000 ms, unbounded); :557 maps FLOAT_CHARGER and OCP to DCP; :736-746 gives DCP 1.5 A clamped to 1 A. Downstream requests the dpdm regulator before every rerun: ds/smb5-lib.c:920-925, ds/pmi632.dtsi:316 (dpdm-supply = <&qusb_phy>). Today's 0x1310 = 0x10 (only plug-in bit set, log line 35), so APSD may well not be done at probe; 0x1307/0x1308 were never read (unverified). No battery risk: FCC stays at 1 A. Suggested for the first test: read 0x1307 and 0x1308 before loading, set PMI632_LOCAL_ICL_MAX_UA to 500000 (one define, :386, the static_assert still holds), and optionally bound the rerun count. |
| Once 0x1042 bit 0 is set, the PMIC charges without any driver or watchdog. A kernel panic, hang or forced power-off skips the shutdown hook, so charging can still be enabled under Nura's own kernel afterwards. | major | qcom_smbx.c:1197-1200 enables; the only disable paths are the devm action :1622-1634 (unbind) and .shutdown :1805-1811. Init clears the watchdog config (:1308-1315) and nothing arms it. emergency restart after panic=10 does not call .shutdown. The report states this and plan step 8 checks 1042 after reboot. Acceptable at 4.20 V on a 4.40 V cell under supervision; it is a reason not to raise the float or leave it unattended. |
| The first test's 4.20 V rests on one device-tree property; the code ceiling is 4.40 V. A dtb without constant-charge-voltage-max-microvolt would program 0x50 (4.40 V) and pass every check. | minor | qcom_smbx.c:1034-1039 falls back to voltage-max-design (4400000 in sdm632-motorola-river.dts); :384 PMI632_LOCAL_FV_MAX_UV 4400000; pre-check :1603-1607 only rejects values above 4.40 V. This is what the brief asked for. Decompiled dtb from my own build has constant-charge-voltage-max 0x401640 (SHA-256 7b8ed779...33ed, identical to theirs). Plan step 4 already requires the dmesg line "float=4200000"; additionally require 1070 = 3c before anything else in step 5, or lower the local ceiling to 4200000 for the first build. |
| Init-sequence writes stay in the PMIC after rmmod, shutdown or a failed probe; only charge enable (and USB suspend on failure) is put back. | minor | qcom_smbx.c:1543-1566 and :1622-1634 touch only 0x1042/0x1340. Persisting: 0x1362, 0x1365, 0x1366, 0x1342, 0x1380, 0x1653, 0x1651, plus 0x1370/0x1061/0x1070. Not a blocker: Motorola's own driver also restores nothing at shutdown and explicitly leaves BC1.2 detection on (ds/qpnp-smb5.c:3163-3200), so the bootloader is used to such state. Differences from what Android leaves: 0x1362 bit 6 = 0 (downstream 1, qpnp-smb5.c:2060-2062) and bit 2 = 0. Whether the registers survive a reboot is unverified; plan step 8 records it. |
| Stop method 2 in the plan (echo 0 > status) leaves USB input suspended after a later rmmod: unbind does not clear 0x1340. | minor | qcom_smbx.c:908-909 sets 0x1340 bit 0; smb_local_stop_charging (:1627-1629) only writes 0x1042. The phone would then run on battery with the cable in until something clears the bit. Plan amendment: after using it, write 1 to status before rmmod, and confirm 1340 = 00. |
| Keeping the driver away at boot depends on modprobe.blacklist= being honoured by every module loader in Nura's boot (initramfs and udev); not verified. | minor | Test plan step 2; the dts node is status okay with a modalias (arch/arm64/boot/dts/qcom/sdm632-motorola-river.dts:300-303). If the blacklist were ignored the driver would probe at boot unsupervised (with the same 4.20 V / 1 A / 500 mA limits). More robust: do not install qcom_smbx.ko under /lib/modules at all and load it with insmod from another path; step 2's lsmod check stays. |
| Two status bits river shows today have no definition in the downstream header, so their meaning during the test is unknown. | minor | Log lines 25-26: 0x1006 = 0x47 (bit 6 set) and 0x1007 = 0x08 (bit 3 set); ds/smb5-reg.h:35-49 defines only bits 2:0 and bit 1. The driver tests only those (qcom_smbx.c:577, :666). Record both before and after. |

No register-safety defect found; the code does what the report says. I reviewed read-only and created no branch or worktree.

Verdict is conditional on these plan amendments (none needs a code change):
- Step 3: also read 0x1307, 0x1308, 0x1090, 0x1060. The report's list already covers 1342, 1362, 1365, 1366, 1380, 1072.
- Step 5: check 1070 = 3c first, before the other registers.
- Step 7: after "echo 0 > status", write 1 back before rmmod and confirm 1340 = 00.
- Prefer insmod from a path outside /lib/modules over relying on the blacklist alone.

Recommended but optional code change before the first load: PMI632_LOCAL_ICL_MAX_UA 500000 (qcom_smbx.c:386), so a charger-type misdetection on the PC port cannot raise the input limit to 1 A.

Small inaccuracies in the report:
- "Downstream writes bit 6 = 1 (qpnp-smb5.c:2056-2058)": the write is at ds/qpnp-smb5.c:2060-2062.
- The termination workaround is gated by the CHG_TERMINATION_WA flag, which is set only for PMI632 (ds/qpnp-smb5.c:284-287); "PMI632-only" is right, the cited lines 3010-3016 are just the comment.
- The report does not mention that Motorola turns hardware JEITA off (ds/smb5-lib.c:6787-6789); its open issue "hardware JEITA thresholds unknown" understates this.
- "APSD may interrupt USB networking": downstream hands D+/D- over through the dpdm regulator before each rerun (ds/smb5-lib.c:920-925); mainline has no such step, which the report does not say.

Unverified by me: the hardware meaning of 0x1365 bit 4 on river (0x1107 after probe is the check, as the report says), whether PMIC charger registers survive a reboot, whether modprobe.blacklist is honoured in Nura's initramfs, the .ko link.

Leftovers: \<SCRATCH>/charger-review0/ (build/ and build.log).

### Review 2: needs-fixes-first

| Blocker | Evidence | Fix |
| --- | --- | --- |
| The hardware_writes list is not complete: it omits the PMIC interrupt-controller writes that requesting the four IRQs causes. Alexander is meant to approve that list as complete and exact. | smb_probe requests bat-ov, usb-plugin, usbin-icl-change and wdog-bark (\<SCRATCH>/charger/linux/drivers/power/supply/qcom_smbx.c:1763-1778). For each, the SPMI arbiter writes to the peripheral's interrupt registers on slave 2: SET_TYPE/POLARITY_HIGH/POLARITY_LOW 0x11-0x13 (drivers/spmi/spmi-pmic-arb.c:851, masked write), LATCHED_CLR 0x14 + EN_SET 0x15 on unmask (:805-814), LATCHED_CLR on every ack (:782), EN_CLR 0x16 on mask/free (:790, :900-901). Register offsets at :600-606. For river's node (pmi632.dtsi:52-55 in the worktree) that is 0x1211-0x1216 bit 2 (bat-ov), 0x1311-0x1316 bits 4 and 7 (usb-plugin, usbin-icl-change), 0x1611-0x1616 bit 1 (wdog-bark). Also missing: reading voltage_now/current_now of the new supply while charging starts ADC conversions on the PMI632 ADC at 0x3100 (qcom_smbx.c:753-768); the gauge already does the same kind of write today. | Add rows to hardware_writes for the interrupt registers (probe: type/polarity/latched-clear/enable; every interrupt: latched-clear; rmmod or failed probe: enable-clear) and one row for ADC conversion requests at 0x31xx. No code change needed. |
| The seven init-sequence writes change PMIC configuration and are never undone: not on rmmod, not on shutdown, not when the probe fails after them. Motorola's fastboot is currently the only thing that charges this phone, and nothing shows it still charges with these values changed. | smb_init_hw writes 0x1362, 0x1366, 0x1342, 0x1365, 0x1653, 0x1651, 0x1380 (qcom_smbx.c:1290-1320, written at :1509). The remove/shutdown action only clears 0x1042 bit 0 (:1621-1634, :1805-1811); the failure action only restores 0x1042 and 0x1340 (:1543-1563). 0x1653 is known to change 0x8f -> 0x00; the current values of 0x1342, 0x1362, 0x1365, 0x1366, 0x1380 on river have not been read (report open_issues). Whether these survive a warm reboot and whether Motorola's bootloader reprograms them is unverified; lk2nd writes nothing to the charger (research file line 76). | For local_strict: before the init sequence, read and dev_info the current value of each init register (plus 0x1370, 0x1061, 0x1070); store them in smb_chip; restore the masked bits in smb_local_stop_charging (rmmod, shutdown) and in the probe-failure path, after charging is disabled. Then rmmod returns the PMIC to the exact pre-test state, and the test plan's step 8 comparison becomes a check instead of an open question. Add the restore writes to hardware_writes. |
| The status work re-runs charger-type detection once per second with no limit while detection is not done. Not a battery hazard, but it is an unbounded hardware write loop on D+/D- and can keep USB data down for the whole session. | qcom_smbx.c:715-730: after three 100 ms tries with -EAGAIN it writes CMD_APSD (0x1341) bit 0 and reschedules itself in 1000 ms, forever. On PMI632 the entry skips 0x1358 (APSD start on CC) because downstream does not define it (smb5_pmi632_init_seq comment, :1276-1289), so whether detection ever completes with TCPM owning Type-C on river is unverified. Downstream re-runs detection once at init for PMI632 (\<SCRATCH>/charger/ds/qpnp-smb5.c:2140-2151), not in a loop. | For local_strict, count reruns in smb_chip and stop after about 3; then fall through to the SDP case (500 mA) and log it once. Reset the counter in the usb-plugin handler. |

| Finding | Severity | Evidence |
| --- | --- | --- |
| The module will autoload: the only barrier in the plan is the command-line blacklist. | major | MODULE_DEVICE_TABLE(of, ...) at qcom_smbx.c:1820; my build's object carries __mod_device_table__kmod_qcom_smbx__of__smb_match_id_table (llvm-nm), and river's dtb has charger@1000 status okay. The blacklist mechanism did work today for other modules (devices/river/logs/2026-12-10-river1-testkernel.txt:27; scripts/river-ramboot-image.sh:119). If the option is mistyped or dropped, the driver probes at boot and enables charging without the 'before' reads or a yes. |
| Battery overvoltage is only logged; the driver takes no action. | major | smb_handle_batt_overvoltage, qcom_smbx.c:918-938: comment says the hardware stops charging automatically; that is unverified for PMI632. For the local entry, clearing 0x1042 bit 0 in this handler when the flag is set would be a cheap second stop. |
| The test plan does not keep the phone awake. If Nura suspends during the 10 minutes, the per-minute readings stop while the PMIC keeps charging on its own. | major | Test plan steps 4-6 have no suspend inhibit; the phone does suspend under Nura (devices/river/logs/2026-12-10-charging-and-sleep.txt:8). The driver has no suspend handling beyond the cable wake IRQ (qcom_smbx.c:1780-1784). |
| The new kernel must have a different release string than river1; mixing modules would not be caught by symbol CRCs. | major | CONFIG_MODVERSIONS is not set (src/config-7.1.3-msm8953:871) and c1eb5905fdce inserts .init in the middle of struct power_supply_desc (include/linux/power_supply.h:284-292 in the worktree). A river1 qcom_qg.ko loaded into this kernel would read wrong descriptor fields. The report says to use a new LOCALVERSION; it should be a hard precondition, including the module copies in the initramfs. |
| A kernel panic leaves charging enabled through the reset; the plan adds panic=10. | minor | The stop runs only from devm (rmmod) and platform .shutdown (qcom_smbx.c:1792-1811); a panic reboot does not call .shutdown. Charging then continues in hardware at 4.20 V / 1 A until the bootloader takes over. The report states this; with the charger watchdog disabled by the init sequence (0x1651, 0x1653) there is no hardware timeout either. |
| Setting ICL_OVERRIDE_AFTER_APSD (deviation from v4) matches downstream for Type-C, but the hardware effect on river is still unverified. | minor | Downstream sets override and high-current mode together for Type-C (\<SCRATCH>/charger/ds/smb5-lib.c:1047-1076) and treats the limit as unbounded without it (:1104-1112). The build's choice is the better-supported one; the 0x1107 read right after probe in the test plan is the right check and should be an abort condition, as the plan has it. |
| A PC port detected as DCP or floating charger gets 1 A, not 500 mA. | minor | qcom_smbx.c:626-631 maps DCP/OCP/FLOAT to DCP; :736-746 then asks for 1.5 A clamped to 1 A. Within the 1 A ceiling of the brief; AICL stays enabled (0x1380 bit 2). |
| checkpatch on the two local patches reports a missing Signed-off-by (expected for local-only commits) and the binding-in-driver-patch warning. | minor | scripts/checkpatch.pl --no-tree on patches/0009 and 0010: 'ERROR: Missing Signed-off-by: line(s)', 'total: 1 errors, 1 warnings, 412 lines checked' and 'total: 1 errors, 0 warnings, 54 lines checked'. The report's '0 errors' was on a diff, not the patch files. |

The code does what the report says and I found no defect that would overcharge the battery, but three things need fixing before the module is loaded on the phone. Nothing was run against the phone; no file in the build worktree was changed.

Corrections to the report:
- **hardware_writes is incomplete.** It lists every write the driver makes directly, but not the interrupt-controller writes (0x1211-0x1216, 0x1311-0x1316, 0x1611-0x1616 on slave 2) or the ADC conversion requests.
- **"The bat-ov, usb-plugin and usbin-icl-change interrupt handlers write nothing"** is true for the driver only; each interrupt acknowledgement writes the latched-clear register.
- **dtbs_check and dt_binding_check are no longer "not run".** I ran both with dtschema in a scratch venv; both pass for the charger node and binding.
- **checkpatch** on the actual patch files gives 1 error each (missing Signed-off-by), not 0.
- **Persistence** of the init-sequence writes is listed as an open issue; I rate it a blocker, because Motorola's fastboot is the only working way to charge the phone today.

Still unverified:
- The .ko link (no full build).
- The hardware effect of the ICL override bit on river.
- Whether charger-type detection completes on river.
- PMI632 hardware JEITA thresholds and termination current.
- Whether the init registers survive a reboot.
- Upstream order of c01b2be3845f and c1eb5905fdce (they touch different files, so either order applies).

Additions to the test plan once the three fixes are in:
- Keep `qcom_smbx.ko` out of the modules folder on the phone for the first boot and load it by path with `insmod`, as a second barrier beside the blacklist.
- Inhibit suspend for the duration of the test.
- Make the new release string a hard precondition.

Leftovers, all under \<SCRATCH>/charger-review1/: build/ (O= dir), venv/ (dtschema), dl/ (four upstream patches fetched for comparison), and the logs olddef.log, prep.log, build.log, dtb.log, bindcheck.log, dtbscheck.log, srcstatus.log. I created no branch and no worktree. smbx.c in that folder and \<SCRATCH>/charger-review1.c were there before I started.

### Review 3: needs-fixes-first

| Blocker | Evidence | Fix |
| --- | --- | --- |
| Stopping does not restore USB input: rmmod, reboot and the failure-free path leave 0x1340 (USBIN_SUSPEND) as it is. Stop option 2 of the plan (`echo 0 > .../status`) sets it, and nothing clears it afterwards. | linux/drivers/power/supply/qcom_smbx.c:1622-1634 (smb_local_stop_charging writes only 0x1042), :1805-1811 (shutdown calls only that), :907-909 (status write sets USBIN_SUSPEND_BIT), :1788 (the restore action that would reset 0x1340 is removed after a successful probe). Downstream: USBIN_CMD_IL_REG = USBIN_BASE + 0x40, USBIN_SUSPEND_BIT BIT(0) (\<SCRATCH>/charger/ds/smb5-reg.h:215-216). Whether 0x1340 survives a reboot into Nura's kernel or into Motorola's fastboot is unverified; if it does, the phone takes no USB power and the only working charging route today (Motorola's fastboot, devices/river/logs/2026-12-10-charging-and-sleep.txt:47-55) may be affected. regmap debugfs cannot write it back (drivers/base/regmap/regmap-debugfs.c:294 undefines REGMAP_ALLOW_WRITE_DEBUGFS), so only reloading the driver could clear it. | In smb_local_stop_charging() also clear USBIN_SUSPEND_BIT in USBIN_CMD_IL after disabling charging (this is the hand-over state: 1340 = 00, 1042 = 00), and log both. In the plan: after every stop and before every reboot require 1340 = 00 and 1042 = 00; if option 2 was used, `echo 1 > status` and then rmmod before rebooting. |
| The plan does not establish any hardware temperature protection, and the driver has none. Hardware JEITA must be assumed OFF on this phone until read. | Motorola's kernel switches hardware JEITA off completely and does temperature limits in software: JEITA_EN_CFG_REG mask 0x3F written 0x00 in mmi_init (\<SCRATCH>/charger/ds/smb5-lib.c:6786-6789), qcom,sw-jeita-enable (ds/pmi632.dtsi:320), mmi temp zones (ds/sdm632-river-common-overlay.dtsi:285-289). What Motorola's bootloader leaves in 0x1090 is unverified: 0x1090 and the thresholds from 0x1094 (smb5-reg.h:103-112) are in neither today's dump (charging-and-sleep.txt:25-41) nor the plan's step 3 list. The driver reads 0x100d only for the health property (qcom_smbx.c:804-820) and never acts on it; if the comparators are disabled those bits stay 0 and 'health Good' / '100d bits 5:2 = 0' in steps 5-6 prove nothing. | Add to step 3 (read-only): 1090, 1092, 1093, 1094-10a3, and for termination/safety 1060, 1067-106a, 106b, 107d-107f, 10a0-10a3 (safety timer location unverified, not in Motorola's header), 10c0, 1106, 1282. Write in the plan that temperature protection is the person at the desk only, keep the 15-35 degC start window, and make the gauge temp limit an automatic stop (see dead-man finding). Do not rely on charger health as an abort signal. |
| hardware_writes is not complete: the SPMI interrupt-controller writes caused by requesting the four interrupts are missing. This list is the approval document. | qcom_smbx.c:1765-1780 request bat-ov (0x12 irq 2), usb-plugin (0x13 irq 4), usbin-icl-change (0x13 irq 7), wdog-bark (0x16 irq 1) per pmi632.dtsi charger@1000. The PMIC arbiter irqchip then writes on slave 2: SET_TYPE/POLARITY_HIGH/POLARITY_LOW (0x11-0x13), LATCHED_CLR (0x14), EN_SET (0x15) and on free EN_CLR (0x16) of each peripheral (drivers/spmi/spmi-pmic-arb.c:601-606, :782, :790, :814, :851, :900-901), i.e. 0x1211-0x1216, 0x1311-0x1316, 0x1611-0x1616. Type/polarity bits are not restored on rmmod. | Add these rows to hardware_writes (bits 2; 4 and 7; 1) with the note that enables are cleared on rmmod and type/polarity stay. No code change needed; they are harmless, but must be in what is approved. |

| Finding | Severity | Evidence |
| --- | --- | --- |
| Unattended overnight charge with this driver: NOT acceptable. | major | No temperature handling (above); the watchdog is switched off and 'bite disables charging' is cleared (qcom_smbx.c:1308-1315), so a hung or panicked kernel leaves the PMIC charging; no termination workaround although Motorola carries a PMI632-only one against overcharge after termination (ds/smb5-lib.c:3010-3016, :4631-4642); hardware termination current, recharge and safety-timer settings unread; gauge not linked. |
| What overnight use would need (none of it exists yet). | major | Verified temperature limits (software JEITA with Motorola's zones or verified hardware JEITA incl. hard limits); watchdog armed with bite-disables-charging and a kernel that pets it; termination observed several times at 4.20 V with no creep, or an equivalent of the downstream workaround; safety timer verified; persistence of 0x1042 after panic/forced reboot verified; several supervised full cycles including suspend. |
| No automatic abort: all limits are checked by hand once a minute over Wi-Fi SSH. If the session drops, nothing stops charging except pulling the cable. | major | test_plan step 6-7; driver has no limit monitoring (only writes listed at qcom_smbx.c:693-1727). |
| Suggested addition for the above: a dead-man loop on the phone. | major | A root shell loop every 5 s reading qcom-qg voltage_now/current_now/temp and running `rmmod qcom_smbx` on any limit or read error, started before modprobe; plus the rule 'shell lost for 60 s = pull the cable'. Keep the phone awake (device.md:149 says USB plugged wakes it at once, but that is one observation). |
| Kernel panic, hang, sysrq-b or long Power press leave 0x1042 = 1; state after such a restart is unverified. | major | Shutdown hook only on orderly reboot (qcom_smbx.c:1805-1811). Today's log shows 1042 = 00 at hand-over after Motorola's fastboot had been charging (charging-and-sleep.txt:47-55), which suggests something clears it, but the log itself says the cause is unknown (:54-55). |
| Suggested check for the above, supervised. | minor | Second session: with the driver loaded and the cable UNPLUGGED, force a restart without shutdown hooks, then read 1042/1006/1340 under Nura's kernel before plugging in. Until then treat every unclean restart as 'unplug first, read registers'. |
| Init-sequence changes are not reversible: 0x1362, 0x1365, 0x1366, 0x1342, 0x1380, 0x1653 keep the driver's values after rmmod/reboot, and there is no tool to write them back. | major | qcom_smbx.c:1290-1321, no restore in :1543-1566 or :1622-1634; regmap-debugfs.c:294. Whether Motorola's fastboot charging depends on any of them is unverified. Suggest saving these registers before smb_init_hw and restoring them in the local stop path for the first tests. |
| Module link and full boot are unverified; a complete kernel+modules build is required before any test. | major | I rebuilt in \<SCRATCH>/charger-review2/build: modules_prepare rc=0, `W=1 drivers/power/supply/` rc=0 with 'CC [M] drivers/power/supply/qcom_smbx.o' and no diagnostic for qcom_smbx.c or power_supply_core.c, dtb rc=0 ('DTC arch/arm64/boot/dts/qcom/sdm632-motorola-river.dtb'). No .ko, no vmlinux. |
| A PC port can end up at 1 A input: CDP, or an APSD 'float'/OCP result, is treated as DCP. | minor | qcom_smbx.c:555-558, :733-746. Also the 1 A value stays in 0x1370 after a DCP session until 1.5 s after the next plug (:957-958). Bounded at 1 A; AICL is on. Plan step 5 already allows 1370 = 14. |
| Abort signals that are weaker than they look. | minor | qcom-qg health only flags overvoltage above voltage-max-design 4.40 V (qcom_qg.c:419), so 'health not Good' will not fire at 4.25 V; use voltage_now. Step 5 checks 100d bits 5:2 but not the AFP bits 1:0 (smb5-reg.h:62-63). No abort for the opposite case (current_now negative with USB in = input suspended/collapsed). |
| Start condition depends on today's fastboot charge. | minor | The phone is charging in Motorola's fastboot now, possibly towards 4.40 V (unverified). With float 4.20 V a battery above about 4.15 V gives inhibit or bat-OV and no useful test; the plan's 3.70-3.95 V window is right and must be enforced (discharge first). |
| Blacklist is the only thing keeping the module from autoloading at boot (node is status okay, module has an OF alias). | minor | qcom_smbx.c:1813-1820; plan step 2 checks lsmod, which makes it observable. Safer for the first boot: do not install qcom_smbx.ko under /usr/lib/modules at all and insmod it from a separate path. |
| Repeated APSD re-run every second while detection is not done, no retry limit. | minor | qcom_smbx.c:723-729. May disturb USB data; no battery risk. Wi-Fi SSH as planned. |
| Review leftovers (nothing removed). | minor | \<SCRATCH>/charger-review2/ with build/, v4chk/, prep.log, build.log, dtb.log. No branch or worktree created; their worktree is unchanged (git status clean). |

The code does what the report says and I found nothing that would program a wrong float voltage or current. Three things must change before the module is loaded on the phone:

1. **Stop path leaves USB input state alone.** "rmmod returns the charger to today's hand-over state" is only true for 0x1042. If stop option 2 was used, 0x1340 stays 01 through rmmod and reboot. Clear it in the local stop function and check 1340 = 00 before any reboot.
2. **"Hardware JEITA thresholds unknown" understates it.** Motorola's own kernel switches hardware JEITA off (smb5-lib.c:6786-6789) and uses software limits, so assume there is no temperature protection in the chip. 0x1090 and the threshold, termination and safety-timer registers are missing from the step 3 read list.
3. **hardware_writes is not complete.** The interrupt-controller writes at 0x1211-0x1216, 0x1311-0x1316 and 0x1611-0x1616 are missing.

Also to correct in the report:
- "Pull the USB cable: always works" is right, but it is the only stop that survives a lost shell, hang or panic; the plan should say so and add a dead-man loop on the phone.
- "Today the bootloader handed over with charging disabled" covers an orderly path only. After a panic or forced power-off, 0x1042 = 1 may persist; that is unverified.
- The init-sequence registers cannot be put back by hand (regmap debugfs is read-only), so "reversible" does not hold for them without a save/restore in the driver.
- Not verified by me or by them: module link, full boot, schema check, anything on the phone, and where the PMI632 safety timer is configured.

Unattended overnight charging with this driver: no.

## RPM sleep statistics and why s2idle is shallow

### Report

An earlier pass of this step had already left a worktree, branch and commit; I re-verified it against source, rebuilt the dtb, corrected the commit message (tree content unchanged) and re-exported the patch. Nothing was run against the phone; no tracked file of the lab repo was touched.

**(a) RPM sleep stats node**

- **Node:** `sram@290000 { compatible = "qcom,rpm-stats"; reg = <0x00290000 0x10000>; };` in `msm8953.dtsi`, between `rng@e3000` and `interconnect@400000`. Mainline msm8996 (msm8996.dtsi:1861), msm8998 (msm8998.dtsi:2157) and sdm630 (sdm630.dtsi:1263-1266) use the same node.
- **Downstream layout:** msm8953-pm.dtsi:270-274 has `reg = <0x200000 0x1000>, <0x290014 0x4>, <0x29001c 0x4>` with `reg-names = "phys_addr_base", "offset_addr"`.
  - The driver reads a 32-bit word at 0x290014 and uses record base = 0x200000 + that word (rpm_stats.c:255-274). It reads 2 records (rpm_stats.c:26, 277-278) of 48 bytes each including client_votes (rpm_stats.c:53-64).
  - The third reg (0x29001c) is unnamed on msm8953 and not used by Motorola's rpm_stats.c (no "heap" in the file). Downstream msm8937, msm8996 and msm8998 name it "heap_phys_addrbase".
- **Mainline behaviour for "qcom,rpm-stats":** `rpm_data` has dynamic_offset = true, num_records = 2, appended_stats_avail = true (qcom_stats.c:362-368, 401). The record base is reg base + (readl(base + 0x14) & 0xFFFF) (qcom_stats.c:20-21, 260-263).
- **Why not the other compatibles:** msm8974, apq8084, msm8226 and msm8916 use a fixed offset 0xdba0 (qcom_stats.c:371-377, 397-400). The msm8916 commit 1c0ac047bbfb says the dynamic word "seems only available on some of the newer firmware versions". Downstream msm8953 does use the dynamic word, so the generic compatible is the match.
- **Open point (unverified):** the two address formulas agree only if the word at 0x290014 is 0x9xxxx. On msm8996/msm8998 the same downstream reg triple and the same mainline node coexist, which suggests it is. Decided on the phone: the two debugfs file names must be readable mode names (vmin plus vlow or xosd).
- **Has anyone posted it?** Not found. No rpm-stats and no qcom,mpm in msm8953.dtsi on upstream/7.1.3/main, barni2000/7.1.3/develop, barni2000/7.3/develop, upstream/master, torvalds or linux-next. GitHub issue search for "rpm-stats" in msm8953-mainline/linux returns only issue 269 (unrelated). Lore search returned 403 and was not circumvented, so lore is unverified.
- **Addresses read:** all inside 0x290000-0x29ffff, the window downstream itself reads at 0x290014. The record addresses lie in downstream's RPM RAM range only under the 0x9xxxx assumption. Details are in hardware_writes; the driver has no write path.

**(b) Why s2idle is shallow, as far as source shows**

1. **s2idle is the only suspend state.** `mem_sleep: [s2idle]` (devices/river/logs/2026-12-10-battery-gpu-baseline.txt:21), meaning PSCI SYSTEM_SUSPEND is not offered (psci.c:582-592). Deep sleep therefore has to come through cpuidle states.
2. **The "failed to set PC mode: -1" line is expected.** The kernel always tries to switch to PC mode when OSI is supported (psci.c:791-795) and this firmware refuses. `force-psci-domains` (msm8953.dtsi:547) then skips the OSI switch (cpuidle-psci-domain.c:165-175; binding text: "already enabled by the firmware and cannot be changed"). With OSI support the domain path is used for s2idle (cpuidle-psci.c:253-271, 80-81) and picks the deepest domain state (pmdomain/core.c:1433).
3. **No system-level idle state exists (main finding).**
   - Mainline's deepest composite is cluster-pc = 0x41000053 per cluster (msm8953.dtsi:274-281). `cluster0_pd` and `cluster1_pd` have no common parent (msm8953.dtsi:597-605).
   - Downstream has a third level "system" at bit shift 8 (msm8953-pm.dtsi:41-47). Its "system-pc" (psci-mode 3) is the only level with `qcom,notify-rpm` (msm8953-pm.dtsi:70-82).
   - By lpm-levels.c:57-58, 1282-1299, 1337-1340 that composes to 0x42000353 (computed, not seen in a log).
   - Mainline never requests it. Whether TZ would start the RPM handshake without it is unverified.
4. **No MPM.** `CONFIG_QCOM_MPM` is not set (config:6737) and msm8953.dtsi has no qcom,mpm node. Downstream has mpm-gic/mpm-gpio (downstream msm8953.dtsi:245-257). Mainline RPM SoCs that have it make the MPM the parent of the cluster domain (agatti.dtsi:206-208, 277-292; sm6375.dtsi:506-508), and its power_off notifies RPM (irq-qcom-mpm.c:295-305). A msm8953-mainline contributor wrote in PR 153 (closed unmerged): "MPM is responsible for deep sleep state which is hard to enter and will need a lot of changes."
5. **Sleep-set votes that can hold CX/XO.**
   - rpmpd sends the same corner to the sleep set unless the domain is active-only (rpmpd.c:985-1023), and the top corner in both sets until sync_state has run (rpmpd.c:1004-1006). PR 153 comments show sync_state pending on msm8953 in one setup.
   - gcc, sdhc_1/2, mpss, wcnss and lpass sit on VDDCX (sdm632.dtsi:99-142). wcnss holds its domains at INT_MAX while running (qcom_wcnss.c:240-242).
   - RPM clocks are voted INT_MAX in the sleep set at handoff (clk-smd-rpm.c:190-211). gcc's "xo" parent is the non-active-only RPM_SMD_XO_CLK_SRC (msm8953.dtsi:1461).
   - RPM regulators are written only to the active set (qcom_smd-regulator.c:72); the effect on RPM's sleep set is unverified. Always-on rails: pm8953 s5 (pm8953.dtsi:190) and l6 (river dts:393).
6. **Other masters.** Modem, WCNSS, ADSP and TZ must also sleep. `CONFIG_QCOM_RPM_MASTER_STATS` is not set (config:5980) and there is no master-stats node, so this cannot be seen yet.

**Sibling comparison:** msm8916 is single-cluster, so its cluster state (0x41000032, msm8916.dtsi:219-233) is the top level. The msm8916 stats commit shows vmin and xosd both at Count 0. I found no mainline statement that msm8916 or sdm630 reaches vdd_min.

Commits:

- `d0f9cf93a2ec` (local) LOCAL TEST ONLY: arm64: dts: qcom: msm8953: RPM sleep stats node

Build evidence:

Run by me in a fresh build dir \<SCRATCH>/sleep/build2 (PATH=/usr/bin first, .config copied from src/config-7.1.3-msm8953):

- `make ARCH=arm64 LLVM=1 O=build2 olddefconfig` -> rc=0
- `make ARCH=arm64 LLVM=1 O=build2 W=1 qcom/sdm632-motorola-river.dtb` -> rc=0, 0 lines containing "warning".

Last lines of \<SCRATCH>/sleep/build2-dtb.log:
```
  HOSTLD scripts/dtc/fdtoverlay
  UPD include/config/kernel.release
  DTC arch/arm64/boot/dts/qcom/sdm632-motorola-river.dtb
make[1]: Leaving directory '<SCRATCH>/sleep/build2'
```

- dtb: \<SCRATCH>/sleep/build2/arch/arm64/boot/dts/qcom/sdm632-motorola-river.dtb, 65194 bytes, sha256 fc182ceb85fb6d7921ebd256689f2dede141d7177b2a11dbb88456462134b988. Identical to the earlier pass's dtb in \<SCRATCH>/sleep/build.
- Decompiled with build2/scripts/dtc/dtc it contains `sram@290000 { compatible = "qcom,rpm-stats"; reg = <0x290000 0x10000>; };`.
- The build was done before the commit message was amended (1148586e28c1 -> d0f9cf93a2ec). The amend changed only the message; the diff is the same 5 added lines.
- Not built: the qcom_stats module, the kernel image, and dtbs_check. `CONFIG_QCOM_STATS=m` is already in the phone config (build2/.config:5981). Whether qcom_stats.ko is among the river1 modules on the phone is unverified.

### Hardware accesses the code performs

| Register | Value | When | Source | Risk |
| --- | --- | --- | --- | --- |
| none (no write path) | n/a | never | drivers/soc/qcom/qcom_stats.c: only readl, readl_relaxed and memcpy_fromio; no writel. qmp_send (line 211) is unreachable: no ddr_stats_offset in rpm_data (362-368) and no qcom,qmp property, so qmp_get returns -ENODEV (qcom_aoss.c:457-459) and the handle is NULL (qcom_stats.c:331-335). The dts node has no clocks, regulators, power domains or interrupts. | None from writes. The node and driver write to no SoC or PMIC register. |
| 0x00290000-0x0029ffff (ioremap of the whole 64 KiB region) | mapping only | read | qcom_stats.c:315 devm_platform_get_and_ioremap_resource; node reg = <0x00290000 0x10000> | Low. Mapping alone touches nothing. Downstream maps 0x290014 in this window from the kernel (rpm_stats.c:264), so it is accessible to the non-secure side there. Same node is in mainline msm8996/msm8998/sdm630. |
| 0x00290014 (4 bytes, RPM dynamic stats offset word) | read; low 16 bits used as offset OFF | read | qcom_stats.c:20-21, 260-263 (once at probe). Downstream reads the same address: msm8953-pm.dtsi:272 'offset_addr', rpm_stats.c:260-270. | Low. Exactly the address downstream reads. Value on river is unknown until read. |
| 0x00290000+OFF (4 bytes, stat_type of record 0) and 0x00290000+OFF+0x30 (4 bytes, stat_type of record 1) | read; ASCII mode names used as debugfs file names | read | qcom_stats.c:265-287 (once at probe); record stride = sizeof(struct sleep_stats) 32 + sizeof(struct appended_stats) 16 = 0x30 (qcom_stats.c:85-96, 284-286) | Low to medium. Inside the mapped window unless OFF > 0xffcc; then the second read (or the later 48-byte reads if OFF > 0xffa0) runs past the mapping and the kernel faults. These equal downstream's addresses (0x200000 + word, rpm_stats.c:273) only if the word is 0x9xxxx (unverified). If not, the reads hit other RPM data RAM bytes in the same window: harmless reads, but garbage file names and numbers. |
| 0x00290000+OFF+0x00..0x2f (record 0) or 0x00290000+OFF+0x30..0x5f (record 1): 32 bytes stats + 16 bytes client votes | read; printed as Count, Last Entered At, Last Exited At, Accumulated Duration, Client Votes | read | qcom_stats.c:129-146 memcpy_fromio, on every read of /sys/kernel/debug/qcom_stats/<mode> (root only, mode 0400, line 281) | Low. Plain RAM reads, no clear-on-read semantics known. Downstream reads the same fields (rpm_stats.c:122-170). If last_entered > last_exited the driver also reads the CPU's arch timer counter (qcom_stats.c:105-106), a CPU register, not MMIO. |

### Test plan (as proposed; see the reviews)

Nothing below was run. All of it needs Alexander's go once the phone is done charging.

**Step 0 — boot the candidate dtb from RAM.**
- Use the river1 kernel with the dtb from build2 (see build_evidence).
- The dtb was built from the same river-custom dts as river1 plus the one node; kernel and modules are unchanged.
- Check that qcom_stats.ko exists for that kernel: `modinfo qcom_stats`. If it is missing, the module has to be built first.

**Step 1 — is the node right?**
- `ls /sys/kernel/debug/qcom_stats/` must show exactly two readable names (vmin plus vlow or xosd).
- Garbage names mean the word at 0x290014 is not 0x9xxxx; discard the node.
- An oops at probe means the offset was above 0xffcc.

**Step 2 — snapshot before and after 10+ minutes of s2idle on battery, then diff.**
The script is saved at \<SCRATCH>/sleep/river-sleep-snapshot.sh (`sh -n` passes). It only reads procfs, sysfs and debugfs. It does not read regmap, gpio or pinctrl debugfs and does not load modules.

```sh
#!/bin/sh
# SPDX-License-Identifier: MIT
# Run ON THE PHONE as root: sh river-sleep-snapshot.sh > /tmp/snap-before.txt ; suspend ; ... > /tmp/snap-after.txt ; diff -u
D=/sys/kernel/debug
sec() { printf '\n===== %s =====\n' "$1"; }
show() { for f in "$@"; do [ -r "$f" ] && { printf -- '--- %s\n' "$f"; cat "$f" 2>&1; }; done; }

sec "0 identity"
uname -r; cat /proc/uptime; date -u +%Y-%m-%dT%H:%M:%SZ; cat /proc/cmdline
show /sys/power/mem_sleep /sys/power/state

sec "1 RPM sleep stats"
ls -d /sys/firmware/devicetree/base/soc@0/sram@290000 2>&1
ls /sys/bus/platform/drivers/qcom_stats/ 2>&1
if [ -d "$D/qcom_stats" ]; then
	ls -la "$D/qcom_stats"
	for f in "$D"/qcom_stats/*; do printf -- '--- %s\n' "$f"; cat "$f" 2>&1; done
else echo "missing: $D/qcom_stats"; fi

sec "2 suspend statistics"
for f in /sys/power/suspend_stats/*; do [ -f "$f" ] && printf '%s: %s\n' "${f##*/}" "$(cat "$f" 2>&1)"; done
show "$D/suspend_stats" /sys/power/pm_wakeup_irq /sys/power/wakeup_count

sec "3 cpuidle"
show /sys/devices/system/cpu/cpuidle/current_driver /sys/devices/system/cpu/cpuidle/current_governor_ro
for c in /sys/devices/system/cpu/cpu[0-9]*; do for s in "$c"/cpuidle/state*; do [ -d "$s" ] || continue
	printf '%s %s name=%s usage=%s time=%s rejected=%s disable=%s s2idle_usage=%s s2idle_time=%s\n' \
	"${c##*/}" "${s##*/}" "$(cat "$s/name")" "$(cat "$s/usage")" "$(cat "$s/time")" \
	"$(cat "$s/rejected" 2>/dev/null)" "$(cat "$s/disable")" \
	"$(cat "$s/s2idle/usage" 2>/dev/null)" "$(cat "$s/s2idle/time" 2>/dev/null)"; done; done

sec "4 power domains"
show "$D/pm_genpd/pm_genpd_summary"
for p in "$D"/pm_genpd/*/; do [ -d "$p" ] || continue; n=${p%/}; n=${n##*/}
	case "$n" in power-domain-c*|cx*|mx*|md*|*vfc|*vfl|*_ao) printf -- '--- %s\n' "$n"
	for f in current_state active_time total_idle_time idle_states sub_domains devices perf_state; do
		[ -r "$p$f" ] && { printf '%s:\n' "$f"; cat "$p$f" 2>&1; }; done ;; esac; done
for f in /sys/bus/platform/devices/*/state_synced /sys/devices/platform/psci/state_synced; do
	[ -r "$f" ] && printf '%s = %s\n' "$f" "$(cat "$f")"; done 2>/dev/null
cat "$D/devices_deferred" 2>&1

sec "5 clocks"
if [ -r "$D/clk/clk_summary" ]; then head -n 3 "$D/clk/clk_summary"
	grep -E '^ *(xo|xo_a|xo_board|bb_clk|rf_clk|div_clk|ln_bb|bimc|pcnoc|snoc|sysmmnoc|ipa|qdss)' "$D/clk/clk_summary"
	echo "--- enable_count > 0"; awk 'NR>3 && $2+0 > 0' "$D/clk/clk_summary"
	echo "--- prepared only"; awk 'NR>3 && $2+0 == 0 && $3+0 > 0' "$D/clk/clk_summary"; fi

sec "6 regulators"; show "$D/regulator/regulator_summary"

sec "7 wakeup sources and interrupts"
show "$D/wakeup_sources"; cat /proc/interrupts

sec "8 remote processors"
for r in /sys/class/remoteproc/remoteproc*; do [ -d "$r" ] && printf '%s name=%s state=%s\n' "${r##*/}" "$(cat "$r/name" 2>/dev/null)" "$(cat "$r/state" 2>/dev/null)"; done
show "$D/interconnect/interconnect_summary"

sec "9 runtime PM"
for d in /sys/devices/platform/soc@0/*/power/runtime_status; do [ -r "$d" ] && printf '%s %s\n' "$(cat "$d")" "${d%/power/runtime_status}"; done | sort | grep -v '^unsupported'

sec "10 battery"
for p in /sys/class/power_supply/*; do [ -d "$p" ] || continue; printf -- '--- %s\n' "$p"
	for a in status capacity voltage_now current_now temp online; do [ -r "$p/$a" ] && printf '%s=%s\n' "$a" "$(cat "$p/$a" 2>&1)"; done; done

sec "11 kernel log"
dmesg 2>/dev/null | grep -i -E 'psci|cpuidle|PM: |suspend|sync_state|rpm|qcom_stats|genpd|wakeup|deferred' | tail -n 120
```
(The saved file is the same script with comments and a few more state_synced paths.)

**How to read the diff**

| Section | Observation | Meaning |
|---|---|---|
| 1 | vmin/xosd Count unchanged across the suspend | RPM never entered vdd_min / XO shutdown; expected if finding (b)3 holds |
| 1 | Count rises but drain is still high | Blocker is outside the SoC rails: panel, touch, Wi-Fi, PMIC rails |
| 1 | "Client Votes" value | Which masters vote against the mode; bit meaning is unverified |
| 3 | s2idle_usage/time of the cpu-pc state per CPU stays near 0, or `rejected` grows | CPUs are not even power-collapsing; firmware refuses the state |
| 4 | power-domain-cluster0/1 idle_states: time in cluster-pc (S2) during the suspend | If it grows while vmin stays 0, cluster PC is reached but the system level is not — matches (b)3 and (b)4 |
| 4 | cx/mx current_state and perf_state, attached devices; any state_synced = 0; any "sync_state() pending" in section 11 | rpmpd is still clamping the top corner in the sleep set (rpmpd.c:1004-1006) |
| 5 | xo with prepare_count > 0, bb/rf/div clocks enabled | XO sleep vote held by APSS |
| 6 | Rails with use count > 0 that are neither always-on nor needed in sleep | Candidate rails keeping power up |
| 2, 7 | suspend_stats success/fail, last_failed_dev, wakeup_sources active_since, /proc/interrupts deltas (arch_timer, smd/smp2p, wcnss, pwrkey), pm_wakeup_irq | Whether the phone stays in s2idle or keeps waking |
| 8 | Remoteproc states | Stopping wcnss/modem for one run (a separate, approved action) would show whether another RPM master is the blocker |

### Open issues

- Unverified: the word at 0x290014 on river's RPM firmware. The node is correct only if it is 0x9xxxx (downstream base 0x200000 + word equals mainline 0x290000 + low 16 bits). Decided by the debugfs file names on first load.
- Unverified: whether qcom_stats.ko exists among the river1 modules on the phone. CONFIG_QCOM_STATS=m is in the config, but I found no qcom_stats file under artifacts/river/river1 and did not unpack anything.
- Lore could not be searched (HTTP 403, not circumvented). 'Nobody posted a msm8953 rpm-stats node' is verified only for torvalds, linux-next, four msm8953-mainline branches and the GitHub issue/PR search. https://github.com/msm8953-mainline/linux/pull/153.patch hit GitHub's rate limit, so the content of the closed MPM PR was not read; only its title, description and comments via the API.
- The system-level PSCI state value 0x42000353 is computed from downstream lpm-levels.c and msm8953-pm.dtsi, not observed. Whether river's TZ accepts it in OSI mode from mainline, and whether TZ starts the RPM handshake without MPM being programmed, is unverified. Requesting it without a working MPM could leave the phone unable to wake; do not try it before step 2 of the test plan gives numbers.
- Unverified RPM semantics: what RPM does in the sleep set for regulators that mainline only ever writes in the active set (qcom_smd-regulator.c:72).
- Downstream sdm632-specific low-power-mode overrides were not checked; only msm8953-pm.dtsi was read. Downstream sdm632.dtsi includes msm8953.dtsi, sdm632-cpu.dtsi and sdm632-regulator.dtsi; whether msm8953-pm.dtsi is the file in effect for XT1962-4 was not shown. The downstream sdm660-pm files saved by the earlier pass are 404 placeholders, so no downstream comparison for sdm630.
- RPM master stats (which of APSS/MPSS/PRONTO/TZ/LPASS blocks sleep) are not available: CONFIG_QCOM_RPM_MASTER_STATS is not set and msm8953.dtsi has no master-stats node (downstream: reg 0x60150, master-offset 4096, msm8953-pm.dtsi:276-282). Not added here; it would need a kernel rebuild.
- Leftovers, nothing deleted: the earlier pass's build dir \<SCRATCH>/sleep/build with build-dtb.log and build-olddefconfig.log; my build dir \<SCRATCH>/sleep/build2; downloads in \<SCRATCH>/sleep/dl (pr153.patch there is a GitHub rate-limit HTML page) and \<SCRATCH>/sleep/ds. The pre-amend commit 1148586e28c1 is now only in the reflog of river-sleep. Reading four upstream branches' msm8953.dtsi fetched those blobs into the shared object store of src/linux-msm8953.

### Review 1: needs-fixes-first

| Blocker | Evidence | Fix |
| --- | --- | --- |
| The node is auto-probed at boot, so the memory reads happen before anyone decides. The test plan assumes a manual first load ("decided by the debugfs file names on first load", "modinfo qcom_stats"), which is not what will happen. | CONFIG_QCOM_STATS=m (src/config-7.1.3-msm8953:5989). The driver exports an OF alias table (worktree drivers/soc/qcom/qcom_stats.c:401 and :406). The staged river1 modules contain the module and the alias: \<SCRATCH>/modstage/lib/modules/7.1.3-river1-g29dc0087d85a/kernel/drivers/soc/qcom/qcom_stats.ko and \<SCRATCH>/modstage-s/lib/modules/7.1.3-river1-g29dc0087d85a/modules.alias:154 (`alias of:N*T*Cqcom,rpm-stats qcom_stats`). The guide says these modules are already on the phone in /usr/lib/modules/7.1.3-river1-g29dc0087d85a/ (docs/guides/custom-kernel.md:22). So udev coldplug will load qcom_stats as soon as the new dtb is booted, and probe reads 0x290014 and the two record headers (qcom_stats.c:261, :275) with no human step. If the offset word were bad, the oops would land in a udev worker during boot (CONFIG_PANIC_ON_OOPS is not set, config:7818), not in a shell where it can be watched. The report also lists the module's presence as unverified; it is present in the staged modules. | No code change needed. Change the test plan: build the first boot image with `--blacklist qcom_stats` (and `--debug-shell` if wanted), as the repo's own procedure requires for drivers under test (docs/guides/custom-kernel.md:171, scripts/river-ramboot-image.sh:17 and :119). Then load it by hand with `modprobe qcom_stats` once Alexander says go. Better still, read the word at 0x290014 first on the already tested river1 boot (see corrections) so the offset is known before the driver ever probes. |
| Step 0 of the test plan cannot be carried out as written: there is no described way to combine the river1 kernel with the dtb from build2. | scripts/river-ramboot-image.sh takes the dtb from the same `--build` directory as the kernel image (scripts/river-ramboot-image.sh:44, :116). \<SCRATCH>/sleep/build2 holds only the dtb, no Image.gz. The only directory with the river1 Image.gz is \<SCRATCH>/kb-river1, which must not be written to. | Plan step: make a new build directory under the work area holding a copy of the river1 Image.gz (and kernel.release as the script expects) plus the new dtb, then run river-ramboot-image.sh on that copy with the blacklist option. Record the SHA-256 of the dtb used (fc182ceb85fb6d7921ebd256689f2dede141d7177b2a11dbb88456462134b988). |

| Finding | Severity | Evidence |
| --- | --- | --- |
| The explanation of why s2idle is shallow is a source-based hypothesis, not evidence, and its "main finding" cannot account for the size of the drain. | major | The only measurement is in devices/river/logs/2026-12-10-charging-and-sleep.txt:7-18: about 216 mA average over 55 minutes asleep, against 303 to 329 mA awake. A missing system-level idle state (no vdd_min / XO shutdown) normally costs a small fraction of that; 216 mA means something large stays powered or the phone is not really idle (CPUs not collapsing, repeated wakeups, panel/backlight, Wi-Fi, modem). The report ranks the missing "system" PSCI level first without any counter showing that CPUs even reach cpu-pc or cluster-pc during s2idle. No cpuidle, genpd or interrupt counters were available to it. |
| The 7 %/h figure itself is weak. The report takes it as given. | major | It is derived from two loaded-voltage readings mapped onto an OCV table (charging-and-sleep.txt:15-18). The log itself calls it an upper bound because the first reading was 4 minutes after unplugging. Battery temperature also fell from 31.1 to 24.2 degC between the readings (line 13), which shifts loaded voltage independently of charge. The true sleep current could be much lower. |
| The claim that the mainline and downstream address formulas agree rests on an inference, though a reasonable one. | minor | Downstream uses the full 32-bit word added to 0x200000 (ds/drivers_soc_qcom_rpm_stats.c:269-273, msm8953-pm.dtsi:270-274). Mainline uses the low 16 bits added to 0x290000 (qcom_stats.c:20-21, 260-266). They match only if the word is 0x9xxxx. Supporting evidence I checked: downstream msm8996, msm8998 and msm8937 carry the same reg triple (ds/sib_*-pm.dtsi), and mainline msm8996/msm8998/sdm630 use the identical node (msm8996.dtsi:1860-1863, msm8998.dtsi:2156-2159, sdm630.dtsi:1263-1266), added by a Qualcomm author in commit 290bc6846547. Nothing shows the value on river's firmware. If it differs, the driver reads other bytes of the same 64 KiB window and shows garbage names; that is a wrong result, not a write. |
| Whether every page of 0x290000-0x29ffff is readable from the non-secure side on river is unverified. | minor | Downstream only ever maps 4 bytes at 0x290014 and one 4 KiB page at 0x200000 + word (rpm_stats.c:264, :273-274). Mainline maps the whole 64 KiB (qcom_stats.c:315) but reads only 0x290014 and the two 48-byte records. If the word is 0x9xxxx these are the same bytes downstream reads, so the practical risk is low. If it is not, a read could land on a page downstream never touched. |
| Out-of-window read if the offset is close to the end of the mapping. | minor | Offset can be up to 0xffff (qcom_stats.c:21); the second record header is read at offset + 0x30 (qcom_stats.c:275, :284-286) and later reads cover offset + 0x5f (qcom_stats.c:135-141). The report states this correctly. Consequence is an oops in the probing task, no panic (config:7818). Reading 0x290014 beforehand removes the doubt. |
| The snapshot script is read-only in the file sense but not entirely side-effect free. | minor | \<SCRATCH>/sleep/river-sleep-snapshot.sh has no redirections to files, no modprobe, no regmap/gpio/pinctrl reads (checked by grep). But the battery section reads `temp` and `voltage_now` (script line 105), which trigger PMIC ADC conversions, and reading clk_summary may briefly runtime-resume clock providers (unverified for this kernel). Both are ordinary and were done in earlier tests; they should be named so the before/after comparison is not blamed on them. |
| dtbs_check was not run, in the build or in the review. | minor | dt-validate is not installed on this desktop. The compatible is listed in the binding (worktree Documentation/devicetree/bindings/soc/qcom/qcom-stats.yaml:24), and W=1 gave no warnings. |
| Lore was not searched, so "nobody posted a msm8953 rpm-stats node" is only verified for the trees listed in the build report. I did not repeat that search. | minor | \<SCRATCH>/sleep/dl/lore1.html is a 146-byte error page. |

Verdict in plain terms: the device-tree node and the address analysis are sound and nothing here writes to hardware, but the test plan must be fixed before the dtb is booted. The two fixes are plan changes, not code changes.

Corrections to the report:

1. "Whether qcom_stats.ko is among the river1 modules is unverified" is resolvable: it is in the staged river1 modules with the `qcom,rpm-stats` alias, and the guide says those modules are on the phone. The consequence the report missed: the driver loads by itself at boot. "First load" is not a human decision unless the module is blacklisted on the kernel command line.

2. Part (b) should be presented as hypotheses ranked by nothing yet. The missing system-level PSCI state and the missing MPM are real gaps in the tree, but they explain the last few mA, not about 216 mA. Until counters exist, "CPUs or peripherals are not idle at all" and "the drain number is wrong" are at least as likely.

3. Cheapest decisive read-only measurements, in order. None needs the new dtb; all can run on the river1 boot already tested, with Alexander's go:
   - Offset word, to settle the node before the driver ever probes: read 32 bits at physical 0x290014 through /dev/mem with an mmap-based tool, for example `busybox devmem 0x290014 32`. This is the exact address downstream reads. If the value is 0x0009xxxx the node is right; the two record names can then be read the same way at 0x200000 + value and + 0x30 and should spell vmin and xosd or vlow. Unverified: that Nura's busybox has the devmem applet, and that this kernel permits the mapping (CONFIG_DEVMEM=y, CONFIG_STRICT_DEVMEM=y, CONFIG_IO_STRICT_DEVMEM not set, config:2756, 7965, 7966; I did not find the arm64 devmem_is_allowed source to cite). Plain read() on /dev/mem will not work for non-RAM addresses on arm64 (arch/arm64/mm/mmap.c:43), so `dd` is not a substitute.
   - Is the phone idle at all: before and after one 10-minute s2idle on battery, record per-CPU `cpuidle/state*/s2idle/{usage,time}` and `rejected`, the cluster power domains' `idle_states`, `/proc/interrupts`, and `/sys/power/suspend_stats`. If cpu-pc and cluster-pc time does not grow by close to the suspend duration, or interrupts keep counting, the problem is upstream of anything RPM-related and the report's main finding is moot. Sections 2, 3, 4 and 7 of the build's script already do this.
   - Only then the RPM counters (vmin / xosd Count and Client Votes) via the new node.
   - A better drain number: rest voltage with the same load and after the same settling time, before and after several hours asleep, at similar temperature. The 55-minute figure is an upper bound from loaded voltage.

4. Not checked by me: the rpmpd, clk-smd-rpm, qcom_wcnss and qcom_smd-regulator line citations in (b)5, the downstream lpm-levels composition 0x42000353, the GitHub PR 153 quote, and the lore search.

Leftovers from this review, nothing deleted: \<SCRATCH>/sleep-review0/build (dtb build), \<SCRATCH>/sleep-review0/olddefconfig.log and \<SCRATCH>/sleep-review0/dtb.log. No branch or worktree was created.


## HX83112A touch following the panel

### Report

Two local commits on branch river-touch make the Himax driver a DRM panel follower when the touch node has a "panel" phandle; both the driver object and river's dtb compile with W=1 without warnings. Nothing was run on the phone, so the behaviour is untested.

Paths below are relative to the worktree \<SCRATCH>/touch/linux.

**What v7.1.3 offers (step 1)**
- `struct drm_panel_follower_funcs` has four callbacks: `panel_prepared`, `panel_unpreparing`, `panel_enabled`, `panel_disabling` (include/drm/drm_panel.h:149-177).
- `drm_is_panel_follower`, `drm_panel_add_follower`, `drm_panel_remove_follower` and `devm_drm_panel_add_follower` all exist (include/drm/drm_panel.h:359-364), with stubs when CONFIG_DRM_PANEL is off (:366-383).
- Adding a follower calls `panel_prepared` at once if the panel is already prepared, and always returns 0 after that; a callback failure is only logged at dev_info (drivers/gpu/drm/drm_panel.c:594-626).
- The add returns -ENODEV with no "panel" property or an unavailable panel node, and -EPROBE_DEFER when the panel is not registered yet (drm_panel.c:516-551).
- Callbacks run under `panel->follower_lock`, synchronously inside `drm_panel_prepare` / `drm_panel_unprepare` (drm_panel.c:127-147, 182-202).
- Precedents: i2c-hid-core defers its work to a workqueue (drivers/hid/i2c-hid/i2c-hid-core.c:1125-1221); novatek-nvt-ts registers its input device only in the first callback and ignores the add's return value (drivers/input/touchscreen/novatek-nvt-ts.c:313-384).

**Commit 1: driver (drivers/input/touchscreen/himax_hx83112b.c, Kconfig)**
- New `himax_start()` (:332-351) is the old probe block moved verbatim: reset, product-id check, chip init.
- Without a "panel" property, probe calls it at the same place and in the same order as before (:434-451), with the IRQ flags unchanged.
- With a "panel" property, probe does no I2C. It registers the input device, requests the IRQ with `IRQF_NO_AUTOEN`, then adds the follower last (:453-459).
- `himax_panel_prepared()` (:353-371) runs `himax_start()` and then `enable_irq`. On failure it logs `dev_err "Failed to start the chip after panel power on: %d"`; a wrong id additionally prints the existing "Unknown product id" (:176-178).
- `himax_panel_unpreparing()` (:373-390) disables the IRQ and releases contacts still down. A `panel_up` flag keeps `disable_irq` balanced when the start failed.
- The PM callbacks do nothing in follower mode (:470, :481). msm blanks the display in its PM prepare phase (drivers/gpu/drm/msm/msm_kms.c:342-350), so the panel callbacks cover suspend.
- Kconfig gains `depends on I2C && (DRM || !DRM)`, as the tree's Novatek driver has (drivers/input/touchscreen/Kconfig:684).

**Probe ordering decision**
- The input device is registered in probe in both modes. `himax_input_register` only reads DT properties (:186-221), so userspace gets a stable event node even when the module loads with the screen off.
- The cost: if the chip is absent or the wrong one, an input device exists that never reports, with a dev_err at each screen-on. On river that matters because the other panel variant uses the Novatek touch.
- The follower is added last so an immediate callback finds the input device and IRQ ready, and devm removes the follower before freeing the IRQ.
- I chose `panel_prepared` rather than `panel_enabled`: river's panel `.prepare` already does regulators, reset, sleep-out and display-on (drivers/gpu/drm/panel/msm8953-generated/panel-motorola-river-624-boe.c, `boe_624_v0_prepare` / `boe_624_v0_on`), and its unprepare always returns 0, so the prepared state stays consistent.
- The full start runs at every panel power-on, with no state kept. A failed start is retried at the next screen-on.

**Commit 2: dts**
- `panel = <&panel>;` in touchscreen@48 (arch/arm64/boot/dts/qcom/sdm632-motorola-river.dts:209-217); the label is `panel: panel@0` (:250).
- The decompiled dtb shows `panel = <0x8d>` matching the panel node's `phandle = <0x8d>`.

Commits:

- `78444fe6dd55` (local) LOCAL TEST ONLY: Input: himax_hx83112b: follow the panel when the node has a panel
- `84c0f3e179de` (local) LOCAL TEST ONLY: river: let the HX83112A touch follow the panel

Build evidence:

All three steps were run and returned 0. Environment: `export PATH=/usr/bin:$PATH`, `make ARCH=arm64 LLVM=1 O=<SCRATCH>/touch/build`, .config copied from src/config-7.1.3-msm8953 then `olddefconfig`. Resulting config has CONFIG_TOUCHSCREEN_HIMAX_HX83112B=m, CONFIG_DRM=y, CONFIG_DRM_PANEL=y.

The builds ran on the working tree before the two commits were made; the tree was clean after committing, so the committed content is what was built.

1. `modules_prepare`: rc 0. Last lines of \<SCRATCH>/touch/prepare.log:
```
  OBJCOPY arch/arm64/kernel/vdso32/vdso.so
  LDS scripts/module.lds
```

2. `make ... W=1 drivers/input/touchscreen/`: rc 0. A grep of \<SCRATCH>/touch/touch-build.log for "warn", "error" or "himax" matches only the compile line. Last lines:
```
  CC [M] drivers/input/touchscreen/s6sy761.o
  CC [M] drivers/input/touchscreen/himax_hx83112b.o
  LD [M] drivers/input/touchscreen/goodix_ts.o
```
This is a directory build: it produces himax_hx83112b.o, not a .ko. modpost and the final module link were not run. `llvm-nm -u` on the object lists `devm_drm_panel_add_follower` and `drm_is_panel_follower` as undefined; both are exported by drm_panel.c (:573, :690 region), which is built in here.

3. `make ... W=1 qcom/sdm632-motorola-river.dtb`: rc 0, no warnings. Whole output (\<SCRATCH>/touch/dtb-build.log):
```
  DTC arch/arm64/boot/dts/qcom/sdm632-motorola-river.dtb
```

`scripts/checkpatch.pl --strict -g river-custom..HEAD`: 0 warnings, 0 checks; the only error on each commit is the missing Signed-off-by, which is intended for local test commits.

Not run: a full kernel build, `modules` / modpost, `dt_binding_check` / `dtbs_check`.

Patches (SHA-256):
- becf40d39ce8c2362712557dff4c74d80411927801a14aae47497ecb84ab053c \<SCRATCH>/touch/patches/0001-LOCAL-TEST-ONLY-Input-himax_hx83112b-follow-the-pane.patch
- 9d2e4d7dc4ead0bf463f3b33d3b2c089c262a8d8918784387e2bb8ae1609453f \<SCRATCH>/touch/patches/0002-LOCAL-TEST-ONLY-river-let-the-HX83112A-touch-follow-.patch

### Hardware accesses the code performs

| Register | Value | When | Source | Risk |
| --- | --- | --- | --- | --- |
| Touch reset line, TLMM GPIO 64 (reset-gpios, active low) | Asserted for 20 ms, then released, then 1.0-1.1 ms wait | First step of himax_panel_prepared -> himax_start, at every panel power-on (and immediately at module load if the panel is already on) | drivers/input/touchscreen/himax_hx83112b.c:139-152 (himax_reset), called from :336; dts sdm632-motorola-river.dts:213 | Low. Same pulse the unmodified probe does; tested today with the screen on (reload and 5 cold boots). New: it now repeats at every screen-on, and the line stays asserted from probe until the first panel power-on (GPIOD_OUT_HIGH at :424). Whether the panel shows a glitch from a touch reset right after display-on is unverified. |
| I2C 0x48, AHB address register 0x00 (32-bit LE) and direction register 0x0c | 0x00 <- 0x900000d0 (ICID address); 0x0c <- 0x00 (read); then a 4-byte read of 0x08 | Product-id check in himax_start, after the reset, at every panel power-on | himax_hx83112b.c:118-132 (himax_bus_read), :154-165, :167-184, called from :338-342 | Low. Sets up a read of the chip id; no persistent state. Unchanged from the existing probe. |
| I2C 0x48, bulk write at 0x00: chip register 0x9000005c (FW ISR / safe-mode flag per driver comment) | 0x00000000 | hx83112a_init, after the id check, at every panel power-on | himax_hx83112b.c:495-503 (from Luca Weiss's series, commit 96bfbfcddc19 in this tree) | Low. Volatile register, unchanged sequence, exercised on this phone today. The register's meaning comes from the driver comment only; unverified against a datasheet. |
| Touch reset line, TLMM GPIO 64 (second pulse) | Asserted 20 ms, released, then 100 ms wait for firmware reload | hx83112a_init, between the two bulk writes, at every panel power-on | himax_hx83112b.c:505-508 | Low for the hardware. Together with the first pulse it adds roughly 145 ms plus I2C time to every drm_panel_prepare, because the callback runs synchronously under the panel's follower lock (drm_panel.c:127-147). |
| I2C 0x48, bulk write at 0x00: chip register 0x1000748c (enable touch algorithm per driver comment) | 0xa55aa55a | Last step of hx83112a_init at every panel power-on; enable_irq follows | himax_hx83112b.c:510-515; enable_irq at :367 | Low. Volatile, unchanged sequence. No flash or firmware write anywhere in the driver. |
| None (panel_unpreparing) | No I2C or GPIO write; only disable_irq and an input-side release of contacts | Before the panel's unprepare, and at driver unbind if the panel is prepared | himax_hx83112b.c:373-390 | None for the hardware. The reset line is left deasserted while the panel is off, as it is today. |
| Probe in follower mode | No I2C transfer. devm_gpiod_get(..., GPIOD_OUT_HIGH) asserts the reset line, as before | Module load / bind | himax_hx83112b.c:424, :434-459 | Low. The chip is held in reset until the first panel power-on if the module loads with the screen off; nothing else differs. |

### Test plan (as proposed; see the reviews)

For Alexander to run from his terminal; nothing here was executed. It needs a test kernel built from river-touch (kernel, himax_hx83112b.ko and the dtb with `panel`), RAM-booted as in docs/guides/custom-kernel.md. On the phone only reads plus `modprobe` are used.

**0. Preparation**
- Keep the module from loading at boot: add `modprobe.blacklist=himax_hx83112b` to the kernel command line of the RAM boot, or build the test initramfs and modules so udev does not autoload it. If the driver is built in (=y), the load-with-screen-off case cannot be tested this way.
- Use Wi-Fi SSH for the suspend steps; USB wakes the phone at once (devices/river/logs/2026-12-10-hx83112a-luca-v1.txt, s2idle section).
- Reads used throughout:
  - `cat /sys/class/drm/card0-DSI-1/dpms` (On / Off)
  - `ls -l /sys/bus/i2c/devices/0-0048/driver` (bound or not)
  - `grep hx83112a /proc/interrupts` (count)
  - `grep -A4 Himax /proc/bus/input/devices`
  - `dmesg | grep -i -E 'himax|0-0048|panel'`
  - `cat /sys/kernel/debug/devices_deferred`
  - `cat /proc/device-tree/soc@0/i2c@78b7000/touchscreen@48/panel | xxd` (property present)

**1. Baseline after boot (module not loaded)**
- `lsmod | grep himax` is empty, the `panel` property exists, no 0-0048 driver link.

**2. Load with the screen off (the original failure)**
- Blank the screen (Power key), confirm dpms Off.
- `sudo modprobe himax_hx83112b`.
- Expect: rc 0; an `input: Himax Touchscreen as ...` line; the driver link present; an `hx83112a` line in /proc/interrupts with a count that does not move; no dev_err; devices_deferred empty.
- Before this change: no input line, not bound.

**3. Screen on**
- Press Power, confirm dpms On, swipe for 5 s.
- Expect: IRQ count rises, touch works in Phosh, no `Failed to start the chip after panel power on` and no `... failed:` line from the panel device in dmesg.
- Optional: `evtest /dev/input/eventN` for coordinates across the full range (0..1079, 0..2269).

**4. Screen off/on, 10 cycles**
- After each On: IRQ count rises with a swipe. While Off: count stays constant.
- Hold a finger down while pressing Power once, then check with evtest that the contact was released (ABS_MT_TRACKING_ID -1) and is not stuck after the next On.
- Watch dmesg for `Wrong event checksum` or `Failed to read input event` right after an On (a stale edge replayed by enable_irq) and note how often.
- Note whether screen-on feels slower (the callback adds about 145 ms).

**5. Suspend/resume (s2idle), USB unplugged**
- `sudo systemd-run --on-active=5 systemctl suspend`, wait at least 60 s, wake with Power.
- Check `/sys/power/suspend_stats/success` increased, then touch and the IRQ count.
- Repeat once with the screen already off before suspending.
- If the panel logs `Failed to initialize panel` on resume, touch is expected dead until the next successful screen-on; record it.

**6. Reload**
- Screen on: `sudo modprobe -r himax_hx83112b && sudo modprobe himax_hx83112b`. Expect a new input device and touch working at once (callback runs immediately).
- Screen off: same reload, then screen on. Expect touch working without another reload.
- `modprobe -r` with the screen on must not print `Unbalanced enable for IRQ` or a WARN.

**7. Negative check, only if convenient**
- A dtb without `panel` in touchscreen@48 should behave exactly as today's river-custom kernel (load with screen off fails silently with -ENXIO).

Record results in a new log under devices/river/logs/ (that file is Alexander's to write and commit).

### Open issues

- Nothing was tested on the phone. Compile and dtb checks only; no .ko was linked (directory build stops at the .o, modpost not run).
- The start sequence runs synchronously inside drm_panel_prepare: two 20 ms reset pulses, a 100 ms wait and I2C at 100 kHz, about 145 ms extra per screen-on (himax_hx83112b.c:139-152, :505-508; drm_panel.c:127-147). i2c-hid avoids this with a work item (i2c-hid-core.c:1159-1171); I kept it synchronous to stay small.
- The chip is re-initialised at every screen-on, although today's log shows touch surviving about 20 blank/unblank cycles and s2idle without re-init (devices/river/logs/2026-12-10-hx83112a-luca-v1.txt, 'Screen off/on cycles' and 'Suspend/resume'). Re-init is the stateless choice; an init-once variant would be faster but relies on that observation holding.
- If the touch driver probes before the panel driver has registered, devm_drm_panel_add_follower returns -EPROBE_DEFER after the input device was registered, so an input device appears and disappears on each deferred retry (himax_hx83112b.c:441-459; drm_panel.c:516-535). It does not occur when the module loads after the panel, as in the test plan. If the panel driver never loads, touch never binds.
- If panel prepare fails (the panel driver returns an error from boe_624_v0_prepare), followers are not called and touch stays off until the next successful prepare (drm_panel.c:129-133). The -110 DSI errors in today's log were on the unprepare side, which always returns 0 in this panel driver.
- Edge interrupt while disabled: whether msmgpio latches a falling edge on GPIO 65 during panel-off and replays it at enable_irq is unverified. Possible symptom is one 'Wrong event checksum' or 'Failed to read input event' line after screen-on. The old probe and resume paths had the same ordering.
- The reset line is not asserted in panel_unpreparing; it stays deasserted while the panel is off, as today. Whether Motorola's downstream driver asserts it on suspend was not checked in this pass.
- The touch supply question from the earlier log (is pm8953_l10 the touch AVDD) is untouched; the node still has no supply.
- The dts panel node's compatible is "motorola,river-panel" (sdm632-motorola-river.dts:251), which no driver under drivers/gpu/drm/panel matches; the BOE driver matches "motorola,river-624-boe" (panel-motorola-river-624-boe.c:271). That lk2nd rewrites the compatible at boot is my assumption from docs/guides/custom-kernel.md:153 ('lk2nd applies its usual changes ... panel'); unverified. The phandle is unaffected either way.
- dt_binding_check / dtbs_check were not run, so schema acceptance of `panel` on the himax,hx83112a node remains unverified (the research note argues it is allowed via touchscreen.yaml).
- No wakeup handling: unlike i2c-hid (i2c-hid-core.c:1209-1217) the driver does not clear wakeup capability in follower mode; it never set any, so nothing changes.
- Leftovers, all under \<SCRATCH>/touch/: the worktree linux/ (branch river-touch in src/linux-msm8953), build/ (O= directory), patches/, and prepare.log, touch-build.log, dtb-build.log. Nothing under the repo was modified apart from the new branch and worktree registration in the git-ignored kernel clone; river-custom is untouched at c3ef646d9d66.

### Review 1: safe-to-try-with-plan

| Finding | Severity | Evidence |
| --- | --- | --- |
| New hardware condition: the touch reset line (GPIO 64) is held asserted while the panel runs its init, whenever the driver binds before the first panel power-on. That covers module load with the screen off and, likely, every boot where the driver binds before the first modeset. The HX83112A is one chip for display and touch; whether its display side initialises with touch reset low is unverified. | major | himax_hx83112b.c:423 requests the line GPIOD_OUT_HIGH (asserted, active low per sdm632-motorola-river.dts:213); in follower mode nothing releases it until himax_start at :336. Before the patch a screen-off probe failed and released the GPIO after himax_reset had left it deasserted (:145). All of today's passes (devices/river/logs/2026-12-10-hx83112a-luca-v1.txt, 'Screen off/on cycles') had the line deasserted during panel init. Worst case is a black screen until the callback finishes or until reboot; no PMIC or battery involvement. |
| Whether the chip answers on I2C at panel_prepared is unverified. At that point the panel has had reset, sleep-out and display-on, but the DSI video stream has not started. If it does not answer, touch is dead in follower mode at every screen-on (with a dev_err), and only panel_enabled or a delayed work item would fix it. | major | The callback runs only after a successful .prepare (drm_panel.c:129-145), and boe_624_v0_prepare releases panel reset and sends sleep-out and display-on (panel-motorola-river-624-boe.c:87-110). The repo evidence for 'only answers while the panel is on' is DPMS Off vs On (hx83112a-luca-v1.txt 'attempt 1' and 'Probe with the screen off'); the research note says vsp/vsn are dummy regulators, so only the panel reset line changes (docs/research/river-open-questions-2026-12-10.md:339). No log covers the window between prepare and video start. i2c-hid has a panel_enabled variant for chips that need it (i2c-hid-core.c:1193-1197). |
| The full start sequence (two touch resets, two register writes) now runs at every screen-on, although the log shows the chip recovering by itself across about 20 blank cycles and s2idle. This adds an untested step to a path that worked: a touch reset right after display-on, before video. | minor | himax_hx83112b.c:359 -> :332-351 and :490-518; hx83112a-luca-v1.txt 'Screen off/on cycles: PASS' and 'Suspend/resume ... PASS'. The report lists this as an open issue; an init-once variant would stay closer to the tested behaviour. |
| The report's open issue about the input device appearing and disappearing on -EPROBE_DEFER is mostly moot, and the dts commit has an ordering effect the report does not mention. fw_devlink treats 'panel' as a supplier, so the touch probe is not called until the panel driver has bound. | minor | drivers/of/property.c:1388 (DEFINE_SIMPLE_PROP(panel, "panel", NULL)) and :1542. The flapping can only occur if fw_devlink gives up waiting (CONFIG_DRIVER_DEFERRED_PROBE_TIMEOUT=10 in the review build's .config; the relax path itself I did not trace, unverified). Consequence for the test: if the panel driver (=m, CONFIG_DRM_PANEL_MOTOROLA_RIVER_624_BOE=m) is missing or lk2nd did not rewrite the compatible, touch never binds. |
| A stale interrupt edge can be replayed at each enable_irq, because msm's irq enable only unmasks and does not clear latched status. The reset pulses in himax_start make an edge on the INT line plausible. | minor | drivers/pinctrl/qcom/pinctrl-msm.c:914-926 (msm_gpio_irq_enable calls msm_gpio_irq_unmask); himax_hx83112b.c:367. Whether the edge latches while masked I did not verify. Expected symptom is at most one extra handler run per screen-on, possibly a 'Wrong event checksum' line (:277); the checksum guard prevents bogus touches. |
| The callback sleeps about 145 ms plus I2C time under the panel's follower lock inside the atomic commit, and a stuck I2C bus would stall every screen-on by the bus timeout. i2c-hid avoids this with a work item. | minor | himax_hx83112b.c:139-152, :505-508; drm_panel.c:127-147; i2c-hid-core.c:1159-1171. Disclosed by the report; acceptable for a local test. |
| Test plan gaps. (1) It starts with the least-tested case (load with screen off); loading with the screen on first is closest to today's passing reload. (2) No check that the display itself comes up after the screen-off load (see first finding). (3) No baseline check that lk2nd rewrote the panel compatible and that the panel driver is bound. (4) Whether modprobe.blacklist stops the initramfs from loading the module is unverified; step 1's lsmod check catches it, but the plan should say to stop there if the module is loaded. | minor | Report test_plan steps 0-3; fw_devlink dependency above; lk2nd device/panel.c:101-109. |
| No .ko was linked by either of us, so modpost has not confirmed the two new DRM symbols resolve. | minor | llvm-nm -u on my himax_hx83112b.o lists devm_drm_panel_add_follower and drm_is_panel_follower; both are EXPORT_SYMBOL in drm_panel.c (:573, after :690) and CONFIG_DRM=y, CONFIG_DRM_PANEL=y in the .config, so it should link. The real test-kernel build will show it. |

Verdict: safe to try from a RAM-booted test kernel. I found no defect in the code, and nothing that can affect the battery, the PMIC or the installed boot. The two real unknowns are hardware behaviours only a phone test can answer.

Corrections to the report:
1. **Probe-defer flapping.** The open issue is overstated. fw_devlink makes the panel a supplier of the touch node (drivers/of/property.c:1388, :1542), so probe is not called until the panel driver has bound. The report does not mention this dependency, which the dts commit introduces.
2. **Stale edge.** msm's irq enable only unmasks (pinctrl-msm.c:914-926), so a replayed edge after each screen-on is plausible rather than merely "unverified". The effect is at most one extra handler run.
3. **lk2nd.** The report left the compatible rewrite as an assumption. It is confirmed from the lk2nd 23.1 source (device/panel.c:101-109, sdm632-mtp-3.dts:95-100), and the phandle is untouched.
4. **Reset line.** The risk entry rates the asserted reset line from probe to first panel power-on as "Low". It is a new, untested electrical state during panel init on a combined display/touch chip. Treat it as the first thing to watch, not as equivalent to today's tests.
5. **"The panel callbacks cover suspend".** This is correct, but it rests on the panel being unprepared in msm's PM prepare. If the display pipeline is not bound, no callback ever runs and touch stays off.

Additions to the test plan (reads plus modprobe, RAM boot only, nothing installed to /boot until all pass):
- **Baseline.** Check that `/proc/device-tree/soc@0/.../panel@0/compatible` starts with `motorola,river-624-boe` and that the panel driver is bound. If `lsmod` shows himax already loaded, the blacklist did not work: stop and fix that first.
- **Order.** Load with the screen on first (closest to today's passing reload), then do the screen-off load.
- **After the screen-off load.** At the first screen-on, confirm the picture actually appears (not only DPMS On) and note any delay or flicker. Stay on Wi-Fi SSH so a black screen does not end the session. If the screen stays black, `modprobe -r` and record it; the likely cause is the reset line held low during panel init.
- **If `Failed to start the chip after panel power on: -6` appears at screen-on.** The chip does not answer before video starts. Stop; the fix is the panel_enabled callback or a delayed work item, not a retest.
- **Per cycle.** Count `Wrong event checksum` lines per screen-on.

Not verified by me: the modpost link of the .ko, behaviour on the phone, the fw_devlink timeout path, and what Motorola's downstream Himax driver does with the reset line on suspend/resume. The saved downstream dts only shows rst-gpio 64 and irq-gpio 65 (\<SCRATCH>/charger/ds/sdm632-river-common-overlay.dtsi:119-128).

Leftovers from this review, all under \<SCRATCH>/touch-review0/: build/ (O= directory), prepare.log, touch-build.log, dtb.log. I created no branch or worktree and changed nothing in their worktree or in the repo.

## Fuel gauge following the current between OCV points

### Report

One local commit on a new branch adds an opt-in coulomb-following mode to qcom_qg.c; it compiles cleanly with W=1 but has never run on hardware. With `follow_current=0` (default) the driver takes the v1 paths only: no new register access, same property list.

Paths below: "ds/" = \<SCRATCH>/qg-soc/ds/ (downstream lineage-23.0 files saved by the earlier pass); "qcom_qg.c" = \<SCRATCH>/gauge/linux/drivers/power/supply/qcom_qg.c at e9806350135b unless marked "v1" (river-custom line numbers).

**What downstream does (verified in source)**
- LSBs: voltage 194.637 uV, current 152.588 uA, signed 16-bit, positive = discharge (ds/qg-defs.h:39-40). v1 uses the same and negates (v1 qcom_qg.c:104-116).
- S2 config registers: 0x51 bits 5:3 = FIFO length minus 1, bits 2:0 = log2(samples) minus 1; 0x52 = sample interval in 10 ms units (ds/qg-reg.h:53-58; ds/qg-util.c:130-185).
- Real-time accumulators: V 0x88 and I 0x8B (3 bytes each, I sign-extended from bit 23), sample count 0x8E; I FIFO at 0xA0 (ds/qg-reg.h:91-96; ds/qpnp-qg.c:368-425).
- Downstream defaults are 5 slots x 128 samples x 100 ms, so 64 s per FIFO (ds/qpnp-qg.c:3209-3212). River's DT overrides only the S3 thresholds (ds/sdm632-river-common-overlay.dtsi:267-268).
- "fifo-done" fires when the configured number of slots has been filled (ds/qpnp-qg.txt:94-100). Its handler reads the configured length of V/I slots and passes them to userspace (ds/qpnp-qg.c:1087-1155, :277-366).
- Outside fifo-done (userspace request, hw init, suspend) downstream does master hold, reads STATUS3 slots plus the partial accumulator, releases, and comments "FIFOs restarted" (ds/qpnp-qg.c:427-452, :455-519, :3593-3612).
- The kernel never computes coulombs. Each entry goes to the closed daemon as {v, i, count, interval} and CC_SOC comes back (ds/uapi-qg.h; ds/qpnp-qg.c:1023-1024).
- fifo-done and good-ocv are wake interrupts downstream (ds/qpnp-qg.c:1276-1285, :3090-3091).

**Why fifo-done counted 1 on river (not resolved from the desktop)**
- 0x4851 and 0x4852 have never been read on river, so the FIFO period under Nura is unknown.
- The interrupt is not a wake source in v1 (v1 qcom_qg.c:626-627), so during the 55 min of s2idle at most one event can be latched and delivered.
- The PMIC does not accumulate across FIFO periods; without a wake each period overwrites the last.
- That leaves about 13 min awake with a count of 1. Candidate explanations:
  - a FIFO period of several minutes (the registers allow up to 8 x 256 x 2.55 s, about 87 min);
  - the rising-edge interrupt (pmi632.dtsi:175 in the worktree) not re-arming;
  - an interaction with v1's hold/release in the handler.
- The prototype therefore does not depend on fifo-done, and its debugfs file shows the live config on first use.

**Design chosen**
- Under the master hold the driver reads 0x51, 0x52, STATUS3, 0x8E, 0x8B-0x8D and the 8 I FIFO slots, then releases (qcom_qg.c:447-560).
- It runs every `follow_poll_secs` (default 30) while awake, on fifo-done, before suspend and after resume.
- Charge added = (sample-weighted mean of the entries used) x (CLOCK_BOOTTIME elapsed since the last accounted sample).
  - If the slots since the last restart cover the elapsed time, only those plus the accumulator are used; this equals the plain sum.
  - Otherwise (FIFO wrapped: suspend, or FIFO shorter than the poll) all valid slots are used, and their mean stands for the whole gap.
- SoC = v1 capacity from the last OCV + counter / full, clamped 0..100, counter saturated at empty/full (qcom_qg.c:580-615).
- Full capacity = SDAM learned value if within 50-150 % of design, else design (qcom_qg.c:563-574).
- A good OCV zeroes the counter and restarts the window (qcom_qg.c:355-360).

**Alternatives rejected**
- Wall-clock integration of the driver's average current with ktime_get: blind in suspend, where the log estimates up to about 216 mA.
- Exact summation of FIFOs on every fifo-done: needs fifo-done as a wake source (a full resume every FIFO period) and trusts an interrupt that fired once today.
- A pure accumulator across sleep: the hardware has no cumulative counter.
- The scheme chosen stays correct whether or not release really restarts the FIFO, because only the mean is taken from the PMIC and the duration from the kernel clock.

**Sanity check against river data**
The logged I FIFO (0x0891 ... 0x0afe) averages raw 2091, which is 319 mA; the driver's current_avg read -334625 uA at the same time (devices/river/logs/2026-12-10-river1-testkernel.txt:75-78).

**Debug surface, only with follow_current=1**
- `charge_now` and `charge_counter` (uAh since the last OCV, negative = discharged).
- /sys/kernel/debug/qcom_qg/follow: v1 capacity next to the new one, counter, sleep uAh/ms, live FIFO config, last window details and raw slots.

**Correction to the research note**
Downstream clears STATUS2 by writing 0 after reading it, inside its qg_read wrapper (ds/qg-util.c:28-54). So "clear-on-read" in docs/research/river-open-questions-2026-12-10.md:176 is not what the source shows; v1's write-to-clear (v1 qcom_qg.c:296) matches downstream.

Nothing in the repo was modified, river-custom is untouched (still c3ef646d9d66), and no phone was contacted.

Commits:

- `e9806350135b` (local) LOCAL TEST ONLY: power: supply: qcom_qg: follow current between OCV points

Build evidence:

Ran, on the content that was then committed unchanged (Ubuntu clang 18.1.3, PATH=/usr/bin first):
1. .config = src/config-7.1.3-msm8953 + `scripts/config -m BATTERY_QCOM_QG`, then `make ARCH=arm64 LLVM=1 O=<SCRATCH>/gauge/kb olddefconfig` and `modules_prepare`. Result: CONFIG_BATTERY_QCOM_QG=m. Log: \<SCRATCH>/gauge/kb-prep.log.
2. `make ARCH=arm64 LLVM=1 O=.../kb -j W=1 drivers/power/supply/` returned rc=0. Log: \<SCRATCH>/gauge/kb-ps.log.

Line 33 of that log is `CC [M] drivers/power/supply/qcom_qg.o`; no warning or error in the log names qcom_qg.c. The only compiler warning is qcom-smbchg.c:1126 (-Wuninitialized), plus kernel-doc warnings for pmi8994_fg.c and qcom-smbchg.c; none of those files is touched by this commit. Last lines of the log:
```
Warning: .../drivers/power/supply/qcom-smbchg.c:1455 This comment starts with '/**', but isn't a kernel-doc comment. ...
static int smbchg_init(struct smbchg_chip *chip)
  AR drivers/power/supply/built-in.a
make[1]: Leaving directory '<SCRATCH>/gauge/kb'
```
Object: \<SCRATCH>/gauge/kb/drivers/power/supply/qcom_qg.o (260896 bytes).

`scripts/checkpatch.pl --no-tree -f --strict drivers/power/supply/qcom_qg.c`: "total: 0 errors, 0 warnings, 0 checks, 1222 lines checked" (run before two small follow-up edits; not re-run).

Not done: no .ko link/modpost, no full kernel build, no dtb build (no dts change), no runtime test. The arithmetic was not simulated on the host.

### Hardware accesses the code performs

| Register | Value | When | Source | Risk |
| --- | --- | --- | --- | --- |
| PMI632 QG 0x4841 DATA_CTL1 bit 0 (master hold) | 0, then 1, then 0 (regmap_update_bits on bit 0 only) | follow_current=0: on each fifo-done interrupt, as v1. follow_current=1: once at probe, every follow_poll_secs (default 30 s, minimum 5) while awake, on each fifo-done, on each good-ocv interrupt, in the suspend callback and in the resume callback. | Existing v1 register and sequence (qcom_qg.c:181-197 qg_master_hold, v1 caller qg_read_fifo_vbat). NEW callers only with follow_current=1: qg_follow_sample at qcom_qg.c:447-560. Downstream does the same hold/read/release in ds/qpnp-qg.c:455-519 and :3593-3612. | Same bit v1 already toggles, but far more often when the parameter is on. Per downstream comments a release restarts the FIFO, so with a 30 s poll fifo-done may stop firing and the PMIC's S3 qualification (N consecutive FIFOs below threshold) may not complete while the SoC is awake; unverified on hardware. No polling happens during suspend. No calibration, IMEI or boot-chain data involved; the bit is volatile. |
| PMI632 QG 0x4842 DATA_CTL2 bit 0 (burst average hold) | 1, then 0 | Each read of current_now (sysfs/upower), unchanged from v1. | Existing v1, unchanged: qcom_qg.c:233-243 (v1 lines 183-193). | None new. Not used by the new code. |
| PMI632 QG 0x4809 STATUS2 (sticky status) | 0x00 (whole register, clears the good-OCV flag after reading it) | On each good-ocv interrupt and in every resume callback, unchanged from v1. | Existing v1, unchanged: qcom_qg.c:346 (v1 line 296). Downstream clears it the same way inside qg_read (ds/qg-util.c:28-54). | None new. The new code never touches STATUS2. A manual debugfs read of 0x4809 does not clear it according to this source reading, but that is unverified on hardware. |
| NEW reads only (no write): 0x4851, 0x4852, 0x480A, 0x488B-0x488E, 0x48A0-0x48AF | none written | Only with follow_current=1, inside each master-hold window. | qcom_qg.c:474-501. Register meanings from ds/qg-reg.h:53-58, :91-96. | Read-only. 0x4851/0x4852 are S2 configuration registers but are never written. SDAM is only read, as in v1. |

### Test plan (as proposed; see the reviews)

Nothing here has been run on the phone. Every step that touches the phone is Alexander's to approve and run (lab safety rules).

**Preparation (desktop, then Alexander)**
1. Build a test kernel from branch river-gauge per docs/guides/custom-kernel.md into a new build directory (not kb-river1). Only qcom_qg.ko differs from river1.
2. Get the new qcom_qg.ko onto the RAM-booted system. Either put it in the RAM-boot addon cpio (no write to the phone), or copy the modules to /usr/lib/modules/<release>/ (a file change on the phone; needs an explicit yes).
3. Enable the mode on the kernel command line of the RAM-boot image: `qcom_qg.follow_current=1` (optionally `qcom_qg.follow_poll_secs=30`). modprobe takes module options from /proc/cmdline, so nothing is written on the phone. Boot once without the option as a control: the property list must be identical to river1 and /sys/kernel/debug/qcom_qg must not exist.

**Read-only commands over SSH**
- A: `cat /sys/module/qcom_qg/parameters/follow_current` (expect Y)
- B: `sudo cat /sys/kernel/debug/qcom_qg/follow`
- C: `cd /sys/class/power_supply/qcom-qg; grep . capacity charge_now charge_counter charge_full current_now current_avg voltage_now voltage_avg temp`
- D: `grep -E 'fifo-done|good-ocv' /proc/interrupts`
- Do not read 0x4809 through regmap debugfs; B and D are enough.

**Test 1: first sample (2 min after boot)**
- In B, note cfg_fifo_len, cfg_acc_len, cfg_interval_ms and cfg_fifo_ms. This is the live S2 configuration that nobody has read yet and it settles the fifo-done question.
- Expect errors 0, empty 0 or 1, samples rising by 1 every 30 s.
- Expect last_covered_ms within about 10 % of last_elapsed_ms and last_whole 0. If so, the "release restarts the FIFO" model holds.
- If last_whole is always 1, the model is wrong or the FIFO is shorter than 30 s. The estimate is still usable; record it.
- With D, check whether fifo-done still counts up while polling.

**Test 2: 30 minutes awake on battery, screen on, Wi-Fi**
- Unplug, wait 2 min, then log B+C every 5 min. A loop on the desktop over SSH is fine.
- Three values to compare at each point:
  - capacity_v1 in B: must stay frozen.
  - capacity in C: must fall.
  - Voltage estimate: voltage_avg looked up in the 25 degC ocv-capacity table of the river dts, as the log did (devices/river/logs/2026-12-10-charging-and-sleep.txt:19-22). Compare the change over the 30 min, not the absolute value, because the loaded voltage reads low.
- Pass criteria:
  - counter_uah / (counted_ms / 3.6e6) is within about 5 % of the mean of the current_avg readings.
  - The capacity drop equals -counter_uah / charge_full_used_uah x 100 within 1 point. At 300-330 mA that is about 150-165 mAh, about 5 points of 3047 mAh.
  - The voltage-table drop is the same within about 2-3 points.
  - last_mean_ua has the same sign and size as current_now (negative on battery).

**Test 3: across a suspend**
- Record B+C+D, suspend for 30-60 min on battery as in today's test, wake with Power, and read B+C+D within 1 min.
- Expect resumes +1 and sleep_ms close to the BOOTTIME minus MONOTONIC difference.
- sleep_uah / sleep_ms gives the average sleep current. Compare it with today's voltage-based upper bound of about 216 mA, and with the voltage-table change over the same sleep.
- The resume sample should show last_whole 1 and last_used_slots equal to cfg_fifo_len, if the sleep was longer than cfg_fifo_ms. If last_used_slots is small or 0x8000 appears in last_i_fifo_raw, the PMIC clears slots on restart; record that.
- If D shows good-ocv +1: anchors +1, counter_uah near 0, and capacity jumps to the new table value. That is the intended re-anchor; read voltage_ocv within 3 min.

**Test 4 (optional): plugged in under Linux**
Battery current is about 0 with USB attached, so counter_uah must stay flat within a few mAh per hour. That is the offset check.

**Stop conditions**
- errors rising, or a "follow_current: FIFO read failed" line in dmesg.
- current_now or voltage_now misbehaving after a poll.
- Any change in charger behaviour.
- Then reboot without the option; nothing persistent was changed.

### Open issues

- Not run on hardware. Whether a master-hold release really restarts the FIFO and accumulator, whether slots keep old values after a restart, and whether samples are lost during the hold are inferred from downstream comments (ds/qpnp-qg.c:497-499, :3606-3612) and unverified on river. The estimator tolerates either answer; the debugfs fields last_covered_ms, last_whole and last_i_fifo_raw show which holds.
- The fifo-done count of 1 is unexplained. Candidates: a long FIFO period left in 0x4851/0x4852 (never read), the rising-edge interrupt not re-arming, or v1's hold/release in the handler. First boot with the prototype shows cfg_fifo_ms; compare with /proc/interrupts.
- Polling may keep the PMIC out of S3 while awake. If each 30 s hold/release restarts the FIFO, the 'N consecutive FIFOs below threshold' qualification may never complete, so the 'awake on USB at 0 mA for 15-30 min' good-OCV experiment from the research note must be run with follow_current=0. Suspend is unaffected (no polling).
- S3/OCV thresholds are not implemented, as instructed. To make good OCVs reachable, downstream writes these at every boot (ds/qpnp-qg.c:2882-3013, :132-157; river DT ds/sdm632-river-common-overlay.dtsi:267-268). 0x485E entry threshold = 15000/610 = 24 (0x18, 14.64 mA). 0x485F exit threshold = (35000 - 24*610)/610 = 33 (0x21, effective 34.77 mA). 0x485D bits 2:0 = S3 qualifying FIFO count minus 1 = 2 (3 FIFOs). 0x4851 bits 5:3 = 4 (5 slots) and bits 2:0 = 6 (128 samples). 0x4852 = 10 (100 ms). 0x4860 bit 7 = 0 (S5 off). 0x4864 bits 3:0 = 0xA (PON OCV delay 512 ms). 0x4859 (OCV timer) and 0x485C (tolerance) are written only if the DT sets them, and river's does not. Live values on river are unknown; these are PMIC writes and need Alexander's explicit approval. With about 216 mA drawn in s2idle, a 15 mA threshold would not be reached anyway.
- The anchor is only as good as the power-on OCV. Today it was taken with USB attached and is probably too high (devices/river/logs/2026-12-10-charging-and-sleep.txt:23). The prototype has no persistence across reboots and no empty-voltage correction, so the phone can shut down while it still shows several percent. Downstream persists SoC/OCV/time in SDAM (ds/qg-reg.h:107-121); that would be a PMIC write and is not implemented.
- After a good OCV taken during a long sleep, charge drawn between that OCV and the resume is not counted, because the OCV has no timestamp. Similarly, if the PMIC sat in S3 without qualifying an OCV, the FIFO holds pre-S3 samples and the sleep drain is overestimated.
- After a wrap, the mean of the last FIFO period stands for the whole sleep. A burst early in a long sleep is missed; a burst just before resume is over-weighted. Exact counting would need fifo-done as a wake interrupt, as downstream does (ds/qpnp-qg.c:1276-1280), which means a full resume every FIFO period.
- Inherited v1 behaviour, unchanged: the OCV lookup is fed decidegrees, so the 50 degC table is always used (about 0.3 points at 4.12 V per the research note); status is always Discharging on river; voltage_ocv goes stale after 180 s. The base capacity is recomputed with the current temperature on each read, as v1 does, so it can move by a fraction of a point.
- The research note's correction 'STATUS2 is probably clear-on-read' (docs/research/river-open-questions-2026-12-10.md:176) is contradicted by ds/qg-util.c:28-54: downstream's read wrapper writes 0 to clear it. The note is a tracked file, so I did not change it.
- The learned capacity of 3047 mAh is used as full (it is within 50-150 % of design). It was presumably learned by Android; its age is unknown.
- follow_current and follow_poll_secs are 0444 and read at probe; switching needs a reboot with a different command line. v1's value is shown live as capacity_v1 in debugfs instead.
- With follow_current=1 on fifo-done, vbat_uv (used only for health) comes from LAST_ADC_V instead of v1's FIFO average, to avoid a second hold/release.
- Leftovers, all under \<SCRATCH>/gauge/: linux (worktree of branch river-gauge in src/linux-msm8953), kb (build dir), kb-prep.log, kb-ps.log, patches/, tools/apply.py and tools/apply2.py (the edit scripts). Nothing was removed. To drop it later: git worktree remove, then delete branch river-gauge.

### Review 1: safe-to-try-with-plan

| Finding | Severity | Evidence |
| --- | --- | --- |
| The resume estimate can still integrate the whole sleep at awake current if the live FIFO period is short. After a wrap, the mean of the last FIFO period is multiplied by the full sleep time. If that period is only a few seconds, it is dominated by the wake-up itself (CPUs, display, device resume), which is the failure the task asked to exclude. The report lists 'a burst just before resume is over-weighted' but does not connect it to the resume itself or gate the test on it. | major | qcom_qg.c:511-512 (whole means all slots), :537-538 (mean x elapsed), resume call at :1186. The period is unknown: 0x4851/0x4852 have never been read; only 8 slots are known (docs/research/river-open-questions-2026-12-10.md:191). Register range allows 8 x 2 x 10 ms = 160 ms up to about 87 min (ds/qg-util.c:130-185). Consecutive I FIFO slots on river ranged 0x0337..0x0ba1 (devices/river/logs/2026-12-10-river1-testkernel.txt:78), which does not settle long vs short slots. Plan gate: Test 3 (suspend) is only meaningful if Test 1 shows cfg_fifo_ms of at least about 30-60 s; otherwise sleep_uah is an upper bound at awake current. Optional code hardening: on a wrapped resume sample, drop the accumulator and the newest slot (index rt_len-1, or fifo_len-1 when rt_len is 0), and show cfg_fifo_ms next to sleep_uah. |
| The wrap test only checks that coverage is short, not that the FIFO really wrapped, so stale slots can be averaged in. With a 30 s poll restarting the FIFO, only the first few slots are rewritten; the rest can be hours old (sleep current, or boot with USB at 0 mA). Any sample that leaves f->last unchanged while the hold/release still restarts the FIFO makes the next sample 'whole' and pulls those stale slots in. The report's claim that the estimate is 'still usable' when last_whole is always 1 does not hold if release does restart the FIFO. | major | qcom_qg.c:511-512: whole = elapsed > rt_ms + max(2000, elapsed/8); use_len = max(fifo_len, rt_len). Paths that leave f->last but still release: every 'goto release' on a read error (:472-497) and the empty case (:530-534), with the release at :558. Slots do keep old values after a restart: boot 1 had STATUS3 = 0x04 with eight valid V slots in two distinct groups (devices/river/logs/2026-12-10-river1-testkernel.txt:43-44). Error is bounded to one poll interval per event (30 s x 300 mA is about 2.5 mAh), but systematic if coverage is short for another reason (for example the real sample period differing from 0x52 x 10 ms by more than 12.5 %). Fix: use slots at or above rt_len only when elapsed_ms >= fifo_len * acc_len * interval_ms; otherwise use rt_len slots plus the accumulator and scale by elapsed. |
| The effect of a 30 s master hold/release on the PMIC state machine is unverified on hardware; follow_poll_secs allows 5 s, below downstream's minimum of 12 s between on-demand holds. | minor | ds/qpnp-qg.c:454 (MIN_FIFO_FULL_TIME_MS 12000) and :471 versus qcom_qg.c:643 and :714 (max(follow_poll_secs, 5U)). The bit and sequence match downstream (ds/qpnp-qg.c:165-180, ds/qg-reg.h:41-42; qcom_qg.c:181-197), are volatile, and v1 already toggles them on fifo-done. A release does not appear to retrigger fifo-done (v1 releases in its handler and the count stayed at 1: devices/river/logs/2026-12-10-charging-and-sleep.txt:10), so no interrupt loop is expected. Plan: keep the default 30 s, never go below 15 s, and run good-OCV experiments with follow_current=0, as the report says. |
| Userspace behaviour changes because the percentage can now reach 0-2 %. upower would then take its critical action (power off), which v1's frozen 79 % never triggered. The anchor bias is unknown, so this could fire early, or the phone could hit PMIC undervoltage while still showing several percent. | minor | qcom_qg.c:597-612 (saturates at 0..full, capacity can be 0). The desktop's /etc/UPower/UPower.conf:67 has PercentageAction=2; the phone's upower config is unverified. No hardware risk. Plan: do not run Tests 2-3 below about 15 % displayed, and treat a upower shutdown as expected. |
| Capacity can jump by more than 1 % in one update at resume and at a re-anchor. No smoothing; inherent to the design. Awake behaviour is fine: steps are about 0.1 % per 30 s at 400 mA, monotonic under constant discharge. | minor | A 55 min sleep at about 216 mA is about 198 mAh, about 6.5 % of 3047 mAh, applied in one step at qcom_qg.c:1186. A good OCV zeroes the counter at :358-363, so the value jumps to the table lookup. Rounding at :612; the base is stable because v1 passes decidegrees and the 50 degC table is always chosen (drivers/power/supply/power_supply_core.c:1143-1154; river dts tables -10..50 at arch/arm64/boot/dts/qcom/sdm632-motorola-river.dts:28). |
| Test plan detail is wrong: 'expect resumes +1' fails when a good OCV arrived during the sleep. Also last_cap is read and written without the lock from the work, IRQ threads and resume. | minor | qcom_qg.c:465-470 (restart path jumps to release before n_resume++ at :548-549); :629-632 (last_cap). Worst case for last_cap is a duplicate or missed power_supply_changed; harmless. |
| The resume callback now does an ADC conversion and an SDAM read that v1's resume did not. Expected to work but untested. | minor | qcom_qg.c:1186 -> :626 -> :587 -> :383 (iio_read_channel_processed on pmi632_adc, per arch/arm64/boot/dts/qcom/sdm632-motorola-river.dts:337-338) and :568 (nvmem read). Device interrupts are enabled in that phase. Stop condition for the plan: any ADC timeout or 'FIFO read failed' line in dmesg after resume. |
| Charge between the last sample and a good OCV, and all drain after a good OCV taken during sleep, is dropped. PMIC time in S3 without a qualified OCV is charged at pre-S3 current. The report already lists these; I confirm them in the code. No persistence across reboot, so each boot re-anchors on the PON OCV and the percentage can jump across reboots; not worse than v1. | minor | qcom_qg.c:358-363 and :465-470; probe anchor at :1072-1076 and counter start at :697-699. The boot-to-probe gap (about 20 s) is not counted; negligible. |

No blocker: nothing in the commit can harm the battery, PMIC state or boot, and the code does what the report says. The two major findings affect only the accuracy of the percentage and should change the test plan.

Corrections to the report:

1. "The scheme chosen stays correct whether or not release really restarts the FIFO" and "if last_whole is always 1 ... the estimate is still usable" are too strong. If release does restart the FIFO but coverage is judged short for another reason (a read error, or a real sample period that differs from 0x52 x 10 ms), the wrapped mode averages in slots that were not rewritten since the restart. Those can be hours old (qcom_qg.c:511-512). Fix proposed under other_findings.

2. The suspend result (Test 3) is valid only if cfg_fifo_ms from Test 1 is long compared with the resume latency, roughly 30-60 s or more. With a short FIFO period the "sleep" mean is the wake-up current multiplied by the whole sleep. Add this gate to the plan.

3. "Expect resumes +1" is wrong when a good OCV arrived during the sleep; the restart path returns before the counter increments (qcom_qg.c:465-470, :548-549).

4. Add to the plan: keep follow_poll_secs at 15 s or more (downstream minimum between on-demand holds is 12 s, ds/qpnp-qg.c:454), do not test near empty (upower may power off at 2 %), and treat any ADC timeout after resume as a stop condition.

I did not verify anything on hardware; the phone was not contacted. I created no worktree and changed nothing in the build worktree or in the repo.

Leftovers, all under \<SCRATCH>/gauge-review0/: kb (build dir), prep.log, ps.log.

## Second round (2026-12-10 evening)

Fix rounds for the touch and gauge prototypes, using the first reviews and the day's
measurements; each followed by a fresh review. Both reviews: **safe to try with the plan**.

**Gauge, one more change after the review** (commit `6e4530f05764`, by the main session): the
reviewer showed that a 1 % floor does not stop upower (it acts at 2 % or below) and that a 0 %
rule on the loaded voltage could fire at 10-20 % under a sustained 0.7-0.8 A. Both rules now
use the window's mean voltage plus the sag of its mean current through 0.25 ohm (river's data
give about 0.4 ohm), neither applies before the first window, and the floor is 3 %. Compiles
with W=1, not reviewed again.

### Touch following the panel: fix round (branch `river-touch2`)

#### Report

I added one local commit (7ef15a8cc294) on the new branch river-touch2, on top of river-touch. It reworks follower mode in drivers/input/touchscreen/himax_hx83112b.c. With W=1, both the driver object and river's dtb compile with no warnings. Nothing ran on the phone, and no .ko was linked.

Paths are in the worktree \<SCRATCH>/touch/linux.

(a) Reset line during panel power-up: in follower mode, probe now requests the reset GPIO as GPIOD_OUT_LOW, which means deasserted because the line is active low (sdm632-motorola-river.dts:213). Code is at himax_hx83112b.c:450-459. The panel's own init therefore runs with touch out of reset, as in today's passing tests. GPIOD_ASIS would not work: gpiolib refuses to set a value on a line that is not already an output (drivers/gpio/gpiolib.c:3762-3763), so the later reset pulse would do nothing. Without a panel property the request is still GPIOD_OUT_HIGH.

(b) Start the chip once: v7.1.3 has panel_enabled and panel_disabling (include/drm/drm_panel.h:149-177), so the driver now uses those instead of prepared/unpreparing (:413-416). panel_enabled is called after the encoder is enabled: drm_atomic_helper.c:1645 runs the bridge pre_enable, :1732-1736 the encoder enable, :1739 the bridge enable, and bridge/panel.c:148 calls drm_panel_enable. The callback runs even though river's panel has no .enable (drm_panel.c:231-252). himax_panel_enabled (:363-392) runs the full start (reset, product-id check, Luca's init) only while chip_started is false. Later enables only call enable_irq. I did not add the product-id read at screen-on: it is an I2C sequence the passing tests never ran, and touch already survived about 20 cycles and two suspends without it. If the panel is already enabled when the module loads, devm_drm_panel_add_follower calls the callback at once (drm_panel.c:616-621), which is the same sequence as today's passing reload. The one-time start still runs synchronously under the panel's follower lock, about 145 ms once, not at every screen-on.

(c) Stale interrupt: there is no cheap way to clear it. For edge interrupts, pinctrl-msm keeps RAW_STATUS_EN set while the line is masked, so an edge latches (pinctrl-msm.c:855-877). The msm irqchip has no irq_set_irqchip_state (chip ops at pinctrl-msm.c:1385-1398), so a clear would return an error. The core cannot hold a replay either, because msm marks every GPIO IRQ as IRQ_DISABLE_UNLAZY (pinctrl-msm.c:1240) and a masked line never reaches the flow handler. The comment at :380-387 records this. The worst case is one extra event read after screen-on; the checksum check drops stale data. Screen-ons no longer pulse reset, so such an edge is less likely than in the previous version.

(d) Without a panel property, behaviour is unchanged: the GPIO is requested asserted, himax_start runs in probe in the same order (:461-465), the IRQ flags have no NO_AUTOEN, and the PM callbacks still disable and enable the IRQ (:493-512). The only difference is that drm_is_panel_follower(), a property lookup with no side effects, now runs before the GPIO request.

(e) A failed start gets a dev_err "Failed to start the chip, retrying at the next panel enable: %d" (:370-375). chip_started stays false, so every later panel enable retries. A successful first start logs one dev_info "Chip started after panel enable". panel_disabling (:394-411) does disable_irq and releases contacts only when irq_on is set, so the IRQ stays balanced after a failed start and on unbind; drm_panel_remove_follower calls panel_disabling when the panel is enabled (drm_panel.c:646-651). Both flags are changed only under the panel's follower_lock.

| Finding addressed | How | Where |
| --- | --- | --- |
| Major: the touch reset line (GPIO 64) stays asserted while the panel initialises when the driver binds before the first panel power-on (GPIOD_OUT_HIGH at the old :423). | In follower mode the reset GPIO is requested with GPIOD_OUT_LOW, which is deasserted for an active-low line. It stays deasserted until the first himax_start, so panel init sees the same reset state as with today's module. Without a panel property the request is still GPIOD_OUT_HIGH. | drivers/input/touchscreen/himax_hx83112b.c:443-459 |
| Major: the chip may not answer on I2C at panel_prepared, before video starts. | Switched to panel_enabled/panel_disabling. drm_panel_enable runs from the bridge enable after the encoder enable (drm_atomic_helper.c:1645, :1732-1739; bridge/panel.c:148), and it calls followers even though river's panel has no .enable (drm_panel.c:231-252). | himax_hx83112b.c:355-416 |
| Minor: the full start sequence (two resets plus init) ran at every screen-on, although touch survives screen-off without re-init. | A chip_started flag makes the start run once, at the first successful panel enable. Later enables only call enable_irq. No I2C traffic is added at screen-on. | himax_hx83112b.c:369-389 |
| Minor: about 145 ms of sleeping under the follower lock at every screen-on. | With the start run once this happens only at the first panel enable (or at module load with the screen on), not at every screen-on. I did not add a work item: the task asks for one only if panel_enabled does not exist. | himax_hx83112b.c:369-378 |
| Minor: a stale latched edge can be replayed at enable_irq. | Documented in a comment. pinctrl-msm latches edges while masked (pinctrl-msm.c:855-877) and has no irq_set_irqchip_state (ops at :1385-1398), so a clear is not possible. IRQ_DISABLE_UNLAZY (:1240) means the core holds no pending replay of its own. Screen-ons no longer pulse reset, which removes the likeliest edge source. The checksum check covers the rest. | himax_hx83112b.c:380-388 |
| Failed starts must be logged and retried, not attempted only once. | dev_err with the error code; chip_started stays false, so every later panel enable retries. irq_on keeps disable_irq balanced. | himax_hx83112b.c:369-376, :399-404 |
| Test plan gaps: order (screen on first), display check after a screen-off load, lk2nd compatible and panel-bound baseline, blacklist check. | Covered in the new test_plan. | test_plan below |

| Not addressed | Why |
| --- | --- |
| No .ko linked; modpost has not confirmed devm_drm_panel_add_follower / drm_is_panel_follower resolve. | The task forbids a full kernel build, and a directory build stops at the .o. llvm-nm -u shows only those two DRM symbols undefined; both are EXPORT_SYMBOL in drm_panel.c (:573, :692) with CONFIG_DRM=y and CONFIG_DRM_PANEL=y. The real test-kernel build will confirm the link. |
| fw_devlink makes the panel a supplier of the touch node (drivers/of/property.c:1388), so touch never binds if the panel driver is missing or the compatible was not rewritten. | This comes from the dts commit and is the intended dependency. Not changed; it is a baseline check in the test plan. |
| Optional product-id read at later screen-ons to detect a chip that lost state. | Left out on purpose: it is a new I2C AHB sequence at every screen-on that the passing tests never ran. It can be added as a log-only check if the phone test shows touch dying after a screen-on. |

#### Test plan

For Alexander to run; none of this was executed. First build a test kernel from river-touch2 with himax_hx83112b=m and the dtb that has `panel`, then RAM-boot it as in docs/guides/custom-kernel.md. On the phone, use only reads and `modprobe` over Wi-Fi SSH. Wi-Fi rather than USB, so that a black screen does not end the session and USB does not wake the phone from suspend.

0. Baseline. If any check fails, stop.
- `lsmod | grep himax` is empty. If the module is loaded, the blacklist (`modprobe.blacklist=himax_hx83112b`) did not stop it: stop and fix that first.
- `tr '\0' '\n' < /proc/device-tree/soc@0/.../panel@0/compatible` starts with `motorola,river-624-boe`, and the panel driver is bound.
- The `panel` property exists in touchscreen@48.
- `cat /sys/kernel/debug/devices_deferred`.

1. Load with the screen ON. This is closest to today's passing reload.
- Confirm `cat /sys/class/drm/card0-DSI-1/dpms` shows On, then `sudo modprobe himax_hx83112b`.
- Expect `input: Himax Touchscreen`, then `Chip started after panel enable` in dmesg.
- The hx83112a count in /proc/interrupts rises with a swipe, and touch works in Phosh.
- No `Failed to start the chip` line.

2. Screen off/on, 10 cycles with the module from step 1.
- After each On, a swipe raises the IRQ count. While Off, the count stays constant.
- dmesg shows NO new `Chip started` line (it starts once only), and you count `Wrong event checksum` / `Failed to read input event` lines per screen-on.
- Hold a finger down while pressing Power; evtest shows the contact released (ABS_MT_TRACKING_ID -1).

3. Reload with the screen on: `sudo modprobe -r himax_hx83112b && sudo modprobe himax_hx83112b`. Expect no `Unbalanced enable/disable for IRQ` and no WARN, and touch works at once.

4. Load with the screen OFF.
- Blank the screen, confirm dpms Off, then `sudo modprobe -r himax_hx83112b; sudo modprobe himax_hx83112b`.
- Expect the driver bound, the input device present, and the IRQ count static.
- The new code makes no I2C access and no reset pulse while the screen is off.
- Press Power and confirm the PICTURE appears, not only that dpms reads On. Note any delay or flicker.
- Expect one `Chip started after panel enable` line and working touch.
- If the screen stays black, run `modprobe -r` and record it.
- If `Failed to start the chip, retrying at the next panel enable: -6` (or another code) appears, record it, then do one more off/on: the retry should start the chip.

5. Suspend/resume (s2idle), twice, USB unplugged.
- `sudo systemd-run --on-active=5 systemctl suspend`, wait at least 60 s, wake with Power.
- Check that /sys/power/suspend_stats/success increased, that touch works, and that there is no new `Chip started` line.
- Repeat with the screen already off before suspending.

6. Cold boot with the module autoloading. This step comes last, and only if 1-5 pass, still from a RAM boot.
- Expect `Chip started after panel enable` once and working touch.
- The display comes up normally.

Record the results in a new log under devices/river/logs/; Alexander writes and commits that file.

#### Open issues

- Nothing was tested on the phone. Only the object and the dtb were compiled; no .ko was linked.
- Init-once assumes the chip keeps its started state across panel disable/unprepare and suspend. Today's 20 cycles and 2 suspends support that, but they were run with the IRQ left enabled and no follower callbacks. If touch dies after a screen-on, nothing re-initialises the chip, and the only fix is a module reload. Detecting that (a product-id read at enable, log only, or clearing chip_started on read errors in the handler) is a possible follow-up.
- The first start (about 145 ms: two 20 ms reset pulses and a 100 ms wait) still runs synchronously under the panel's follower lock in the atomic commit, once per bind. A failed start repeats the first reset pulse at every screen-on until it succeeds, with no retry limit. On a board where the id never matches, that means one reset pulse and a dev_err per screen-on.
- A latched falling edge on GPIO 65 while the screen is off can cause one extra event read after enable_irq; msm offers no clear (pinctrl-msm.c:855-877, :1385-1398). The checksum check drops the stale data. Not measured.
- The reset line is deasserted from probe onward in follower mode, including when the screen is off. The power-on state before the first load after a cold boot (left by lk2nd) is unverified. Driving it deasserted matches the state today's driver leaves after himax_reset.
- panel_disabling is called only from drm_panel_disable. If the display pipeline is not bound, or panel-bridge self-refresh skips the disable (bridge/panel.c:159-167), no callback runs. Not relevant to msm on river as far as I can tell, but not verified.
- Leftovers: worktree \<SCRATCH>/touch/linux (branch river-touch2 in src/linux-msm8953), build dir \<SCRATCH>/touch/build, patches in \<SCRATCH>/touch/patches, and the logs olddefconfig.log, prepare.log, touch-build.log and dtb-build.log in \<SCRATCH>/touch/. No tracked file in the repo was modified and nothing was committed there; river-touch and river-custom are unchanged.

#### Review: safe-to-try-with-plan

| Finding | Severity |
| --- | --- |
| Init-once has no recovery path. If the chip comes back from a panel-off in safe mode or without its touch algorithm, nothing restarts it: chip_started is never cleared, and the IRQ handler only logs read errors. Today's evidence supports the assumption, because the panel driver asserts panel reset at unprepare and touch still survived about 20 cycles. But those cycles ran with the IRQ left enabled, so they never exercised disable_irq while the panel was off. The report discloses this as an open issue. | minor |
| Cold boot: if the first start fails at the boot-time modeset (for example the chip is not yet answering), touch stays dead until the screen is blanked and unblanked once, because the retry only runs at the next panel enable. Test-plan step 6 does not say this. It should say to do one off/on and look for the 'Failed to start the chip' line before declaring a cold-boot failure. | minor |
| Test-plan step 0 uses the placeholder path /proc/device-tree/soc@0/.../panel@0/compatible. Alexander needs the real path, or a find command, to run it as a read. | minor |
| The first start (two 20 ms reset pulses, 100 ms wait, I2C) runs under panel->follower_lock, after backlight_enable, inside the atomic commit. It runs once per bind, and also at every screen-on while it keeps failing, with no retry limit. Acceptable for a local test and disclosed. A stuck I2C bus would stall each screen-on by the bus timeout until it succeeds. | minor |

The report's claims hold. I found no code defect and no regression against river-touch. All five required design changes (a-e) are implemented as described, and the cited code locations match. Corrections and additions:
1. The report undersells the switch to enable/disable. On river, panel unprepare already failed once during suspend with -110 (log :79-81). That leaves panel->prepared set, so with the river-touch prepared/unpreparing design touch would have stayed dead after such a resume. The enable/disable design avoids this. It is worth recording as a reason for the change.
2. Test plan, step 6 (cold boot): if touch is dead, check dmesg for 'Failed to start the chip' and do one screen off/on before calling it a failure, because the retry only runs at a panel enable.
3. Test plan, step 0: replace the 'soc@0/.../panel@0' placeholder with the real path, e.g. found with `find /proc/device-tree -name compatible -path '*panel*'`.
4. Test plan, step 2: if touch stops working after a screen-on, the recovery is `modprobe -r himax_hx83112b; modprobe himax_hx83112b` with the screen on. Record which cycle it happened on: that is the init-once assumption failing.
My build leftovers are all under \<SCRATCH>/touch-review/: build/ (the O= directory), olddefconfig.log, prepare.log and touch-build.log.

### Fuel gauge following the current: fix round (branch `river-gauge2`)

#### Report

I added one local commit, 490b94604173, on the new branch river-gauge2, on top of river-gauge e9806350135b. It touches only drivers/power/supply/qcom_qg.c. It compiles with W=1 and gives no warning for that file. It has not been run on the phone. All the changes take effect only with follow_current=1. With the option off, the driver behaves as v1: the only v1 code that moved is the resume path, which still runs qg_update_ocv before qg_read_vbat.

Line numbers below refer to qcom_qg.c in the new worktree.

**(1) Stale FIFO slots.** The old test compared the time elapsed with the time the fresh slots covered. It is replaced. Slots at or above STATUS3 are now used only when at least (fifo_len + 1) slot periods have passed since the last hold release (:573). That is 691 s with river's config. Otherwise only the slots since the release plus the accumulator are used. The release time is now recorded after every release, including after a read error or an empty window (:630), so those paths can no longer bring stale slots in. use_len is capped at fifo_len.

**(2) Wake-up in the resume estimate, quantified.** The resume figure uses all 8 slots, which is 2048 samples at 300 ms. Waking up before the resume callback takes about 1-2 samples at about 200 mA, against 30.6 mA asleep (river3 log :33-35). Each such sample moves the mean by about 0.08 mA. Over the 2474.8 s sleep that is about 0.06 mAh, about 0.3 % of 21.7 mAh. So the effect is negligible with 76.8 s slots.
- Cheap fix applied anyway: after a long sleep the partial accumulator is left out (:589). It is the only part that can hold the wake-up, and leaving it out costs nothing because 8 full slots remain.
- The reviewer also suggested dropping the newest slot. I did not: a slot that ends inside a ~0.3 s wake has about a 0.4 % chance and holds at most 1 of 256 samples.
- The 7 % gap measured today (21.7 against 23.4 mAh) is about one poll period of awake drain that had not been counted yet: 30 s × about 200 mA = 1.7 mAh. It is not a wake-up bias, which would push the other way. Readings of the counter lag by up to one poll.

**(3) Locking.** A new `follow_lock` (:181), taken before `qg->lock`, protects all follow state: the anchor, the samples, the counter clamp, last_cap, the property readers and debugfs. The good-ocv IRQ and resume now set the anchor and recount under it. power_supply_changed() is called after the lock is released. Two side changes:
- Setting an anchor now only restarts the clock (:399). It no longer forces an extra hold.
- The resume count now goes up on every resume (:1350), including one with a new good OCV.

**(4) Minimum poll interval.** Downstream refuses back-to-back on-demand FIFO reads within MIN_FIFO_FULL_TIME_MS = 12000 (ds/qpnp-qg.c:454 and :466-471). The minimum for follow_poll_secs is raised from 5 to 15 s (:116). Holds triggered by the poll, fifo-done or good-ocv are also skipped if the last release was under 12 s ago (:510); they show as `skipped` in debugfs. Suspend and resume always take their sample, as downstream does (ds/qpnp-qg.c:3593-3612). The default stays 30 s, the value tested today.

**(5) The 76 -> 73 jump at reload.** From the code, only qg_update_ocv changes the base percentage, and only when STATUS2 reports a good OCV. It is called from the good-ocv IRQ and from resume. There was no resume between the reload and the first logged sample.
- Temperature cannot explain it. The OCV lookup is fed decidegrees (about 248), so the 50 °C table is always picked (power_supply_core.c:1134-1158).
- Probe anchored on the power-on OCV, 4094189 µV. In the 50 °C table (river dts, table-5) that is 76.1 %, matching the logged charge_now of 2315720 = 0.76 × 3047000.
- 73 % needs an OCV of about 4.057-4.067 V. The counter was still 0, which fits a re-anchor.
- So a good-ocv interrupt was delivered after the module re-requested its IRQ, and 0x74 held the PMIC's own good OCV of about 4.06 V. That OCV was most likely taken during the sleep. This is inferred; the IRQ count and voltage_ocv were not logged.
- Fix: at probe the driver now checks STATUS2 and, if a good OCV is pending, uses it as the first anchor (:1229-1240). Debugfs shows `pon_ocv_uv` and `probe_good_ocv`. A good OCV that arrives later is a real correction and still jumps by design.

**(6) Near empty.** The reported values are now 0 % (and charge_now 0) when the voltage is below 3.40 V. They are at least 1 % (and full/100) when it is at or above 3.50 V (:124-125, :694-707). The counter itself is not changed by these rules.
- The voltage is the mean of the same window as the current, from the V FIFO 0x90 and the V accumulator 0x88; the format is in ds/qpnp-qg.c:375-411. Before the first sample it falls back to the last ADC reading (`qg_follow_vbat`, :649), which is what downstream uses.
- Basis: downstream holds 1 % while VBAT >= cutoff + 50 mV (ds/qg-soc.c:52-60). The cutoff defaults to 3400 mV (ds/qpnp-qg.c:3205) and is 3350 mV on river (ds/sdm632-river-common-overlay.dtsi:252). 3.50 V is 3 % in river's 25 and 50 °C tables.
- Debugfs shows `v_rule` (0 = counter, 1 = 1 % floor, 2 = 0 % rule) and `v_rule_uv`.

**(7) current_avg = 0, fixed.** The S2 average registers seem to show the last completed FIFO slot: at boot the S2 average read 4.072 V / 30.7 mA, the same as slot 7 (river3 log :28-29). With a hold and release every 30 s, the FIFO restarts before any 76.8 s slot completes, so those registers never update. That is inferred, not verified. With follow_current=1, current_avg and voltage_avg now report the last window's means (:1082, :1102) and fall back to the registers before the first sample.

**Not done in this round:** nothing is saved across reboots (no new SDAM writes), and that stays open. Nothing in the repo was modified. river-gauge is still e9806350135b and river-custom is still c3ef646d9d66. No phone was contacted.

| Finding addressed | How | Where |
| --- | --- | --- |
| (1) Stale FIFO slots averaged in after a wrap or restart: the old test only checked coverage | Slots at or above STATUS3 are used only if since_restart_ms >= (fifo_len + 1) * slot_ms; otherwise only the slots since the release plus the accumulator. The release time is recorded after every release, including after errors and empty windows. use_len is capped at fifo_len. Debugfs shows last_since_restart_ms. | qcom_qg.c:566-575, :630 (worktree \<SCRATCH>/gauge/linux) |
| (2) The resume estimate uses a last FIFO period dominated by wake-up activity | Quantified: about 0.08 mA of bias per wake sample out of 2048 samples, about 0.06 mAh over a 2475 s sleep (about 0.3 %). Cheap fix: after a long sleep the partial accumulator is left out (last_acc_dropped in debugfs). The newest slot is kept (about a 0.4 % chance it holds 1 of 256 wake samples). The measured 7 % gap is explained by the counter lagging up to one poll (30 s x about 200 mA = 1.7 mAh). | qcom_qg.c:588-595 |
| (3) last_cap and the anchor are not locked against the work, IRQ threads and resume | New follow_lock, taken before qg->lock. It covers the samples, the counter clamp, last_cap, the anchor in the good-ocv IRQ and in resume, the sysfs readers and debugfs. Lockdep asserts are in qg_follow_sample, qg_follow_get, qg_follow_update and qg_update_ocv. power_supply_changed is called outside the lock. The resume count now goes up on every resume. | qcom_qg.c:181, :394-400, :505, :682, :719-736, :749-755, :917-931, :1013-1047, :1229-1240, :1326-1356 |
| (4) The follow_poll_secs minimum of 5 s is below downstream's 12 s between on-demand holds | The minimum is now 15 s (QG_FOLLOW_MIN_POLL_SECS), with downstream's MIN_FIFO_FULL_TIME_MS 12000 (ds/qpnp-qg.c:454, :466-471) cited. Holds triggered by the poll, fifo-done or good-ocv within 12 s of the last release are skipped and counted as 'skipped'. Suspend and resume are exempt, as downstream's suspend path is (ds/qpnp-qg.c:3593-3612). Default stays 30 s. | qcom_qg.c:112-117, :508-513, :742-745 |
| (5) Capacity jumped 76 -> 73 at the reload with follow_current=1 | Explained from the code: only qg_update_ocv (good-ocv IRQ or resume) moves the base. Temperature cannot, because decidegrees always select the 50 degC table. 4094189 uV = 76.1 % at 50 degC; 73 % needs an OCV of about 4.06 V. So a good-ocv IRQ delivered after the IRQ was re-requested re-anchored on 0x74, probably measured during the sleep. That part is inferred. Fix: probe now uses a pending good OCV as the first anchor. A later, genuinely new good OCV still jumps by design. | qcom_qg.c:1229-1240; debugfs pon_ocv_uv, probe_good_ocv, anchors |
| (6) Near empty, a drifted counter can show 0-2 % and make upower power off early | Reported capacity and charge_now are 0 when the window-mean VBAT is below 3.40 V, and at least 1 % (full/100) when it is at or above 3.50 V. The counter is unchanged. Before the first sample the last ADC reading is used. Basis: downstream's 1 % hold at cutoff + 50 mV (ds/qg-soc.c:52-60), cutoff 3400 mV default / 3350 mV on river. | qcom_qg.c:119-125, :647-656, :694-707 |
| (7) current_avg stayed 0 | Likely cause: the S2 average registers seem to show the last completed slot (river3 log :28-29), and the 30 s hold/release restarts the FIFO before a 76.8 s slot completes. With follow_current=1, current_avg and voltage_avg now report the last window's means, falling back to the registers until the first sample. | qcom_qg.c:1070-1110 |
| Reviewer: test plan says 'expect resumes +1', which fails if a good OCV arrived during the sleep | n_resume is now incremented in the resume callback itself, whatever the sample does. | qcom_qg.c:1350 |

| Not addressed | Why |
| --- | --- |
| Persistence across reboots (downstream SDAM SoC/OCV/time) | Excluded by the task for this round: it would need PMIC writes. Still open. |
| Charge between the last sample and a good OCV, and drain after a good OCV taken mid-sleep, is dropped; time in S3 without a qualified OCV is charged at pre-S3 current | Inherent to the design: the good OCV has no timestamp. Unchanged; still open. |
| Smoothing of jumps at resume and at a genuine re-anchor | Not requested. A genuine new good OCV is a correction; only the stale-at-probe case was removed. |
| Resume path does an ADC/SDAM read (thermistor, learned capacity) | Still the case (qg_follow_get from qg_follow_update). Worked today on hardware; kept as a stop condition in the plan. |

#### Test plan

Every phone step is Alexander's to approve and run. The test is read-only except the module reload with follow_current=1.

**Preparation (desktop, then Alexander)**
- Build qcom_qg.ko from river-gauge2 into a new build directory (not kb-river*).
- Put it in the RAM-boot addon or reload it as today: `modprobe -r qcom_qg && modprobe qcom_qg follow_current=1`.
- Read with: `cat /sys/kernel/debug/qcom_qg/follow` (call it B); `cd /sys/class/power_supply/qcom-qg; grep . capacity charge_now charge_counter current_avg voltage_avg voltage_now` (C); `grep -E 'fifo-done|good-ocv' /proc/interrupts` (D).

**T0, right after the reload (checks finding 5)**
- Record pon_ocv_uv, probe_good_ocv, anchors and ocv_uv.
- Pass: capacity right after the reload equals capacity 2-3 min later, within 1 point, while the counter is about 0.
- If probe_good_ocv=1, ocv_uv must differ from pon_ocv_uv, and no jump may follow.
- If the value still jumps with anchors rising after probe, D's good-ocv count shows a fresh OCV. Record it: that jump is by design.

**T1, 1 h awake on battery (sleep inhibitor held), B+C every 5 min**
- skipped stays 0 at the default 30 s poll.
- last_whole is 0 and last_since_restart_ms is about 30000.
- last_used_slots is 0 at first, then STATUS3 slots appear only within 77 s of the release.
- current_avg is now non-zero and matches last_mean_ua. voltage_avg matches vavg_uv and sits a little above voltage_now's floor.
- counter_uah / (counted_ms / 3.6e6) is within about 5 % of the mean of current_avg.
- The capacity drop equals -counter / 3047 mAh × 100 within 1 point.
- Compare with the 50 degC OCV table: look up vavg_uv in table-5 at the start and at the end. The change should agree within 2-3 points; the absolute value reads low under load.
- Compare with the FIFO-derived current: last_mean_ua against today's awake range of 192-281 mA.

**T2, one 30-minute s2idle on battery**
- Record B, C and D before; wake with Power; read B, C and D within 1 min.
- Expect resumes +1, even if anchors also rose.
- 30 min (1800 s) is more than the 691 s threshold, so expect last_whole=1 and last_acc_dropped=1.
- sleep_uah / sleep_ms should match about 30.6 mA within about 10 %.
- With no good OCV during the sleep, the expected counter change is 30.6 mA × 0.5 h = about 15.3 mAh, plus awake time at about 200 mA. Allow up to about 1.7 mAh of lag (one 30 s poll).

**T3, fast check of the 1 % floor and the 3.40 V rule (reasoning from logged values, no discharge)**
- During T1 and T2, v_rule must stay 0, with v_rule_uv equal to vavg_uv at about 3.9-4.1 V, both far above 3.50 V.
- From code lines :694-707, with the logged values:
  - vavg_uv >= 3500000 and a counted capacity of 0 must report 1.
  - vavg_uv < 3400000 must report 0 whatever the counter says.
  - Between the two, the counted value is reported.
- Check this arithmetic against one logged B snapshot by hand: capacity = round((base_uah + counter_uah) × 100 / full). Then confirm the voltage rule would not apply at the logged v_rule_uv.
- Do not run below about 15 % displayed.

**Stop conditions**
- errors rising, or 'follow_current: FIFO read failed' in dmesg.
- An ADC timeout after resume.
- skipped rising at the 30 s poll.
- capacity reading 0 or 1 while v_rule_uv is above 3.6 V.
- Then reload without the option; nothing persistent is changed.

#### Open issues

- Not run on hardware. The 76 -> 73 explanation (a good-ocv IRQ delivered after the IRQ was re-requested, using 0x74 from the sleep) is inferred from the code and the OCV tables. Neither the IRQ count nor voltage_ocv was logged after the reload.
- The explanation for current_avg = 0 is inferred: the S2 average registers seem to show the last completed slot (river3 log :28-29), and a 30 s restart prevents any 76.8 s slot from completing. voltage_avg in follow mode was not logged today and is now replaced by the window mean anyway.
- Unknown whether the PMIC FIFO overwrites (ring) or stops when it is full during a long sleep. If it stops, the mean taken after a long sleep is the first 614 s of the sleep, including the suspend-entry tail. Today's 21.7 against about 21.0 mAh of pure sleep drain suggests the effect is small, but it is unverified.
- The 0 % rule uses the mean voltage of the last window, about 30 s while awake. A sustained heavy load near 10 % charge could pull it below 3.40 V (for example, OCV 3.69 V minus 1.5 A × about 0.2 ohm) and make upower power off. This is intended fail-safe behaviour, but untested. Before the first sample it falls back to the instantaneous LAST_ADC_V.
- New PMIC accesses with follow_current=1. Probe now reads STATUS2 and writes 0 to it: the same write v1 already does on each resume and good-ocv IRQ, now done once earlier. Each sample also reads 0x4888-0x488A and 0x4890-0x489F (read-only), so the hold is 8+1 register reads longer.
- Nothing is saved across reboots: each boot anchors on the power-on OCV, which is probably high when taken with USB attached. Unchanged in this round and still open, as instructed.
- Readings of charge_counter and capacity lag the true value by up to one poll period (30 s, about 1.7 mAh at 200 mA awake). This explains today's 7 % gap after the sleep.
- checkpatch was not re-run after the final small edit, which moved the INIT-mode f->last assignment ahead of the hold. The W=1 build was run after it.
- Leftovers, all under \<SCRATCH>/gauge/: linux (worktree of river-gauge2), build/, prep.log, ps.log, dtb.log, patches/ (0001 = the original e9806350135b, 0002 = this round), tools/block.c (edit input). To drop them later: git worktree remove, then delete branch river-gauge2.

#### Review: safe-to-try-with-plan

| Finding | Severity |
| --- | --- |
| The 1 % floor does not stop upower from powering off. upower takes its critical action when the percentage is at or below PercentageAction, which is 2 by default. A reported 1 % (or 2 %) therefore still triggers the power-off. River's status is always Discharging, so the action applies. Finding (6) is followed to the letter but misses its stated purpose: a drifted counter still powers the phone off early while VBAT is at or above 3.50 V. | major |
| The 0 % rule at 3.40 V on the 30 s window mean can power the phone off at about 10-20 % under a sustained load. On river's own data the effective cell plus path resistance is about 0.4 ohm, so a 30 s mean of about 0.7-0.8 A at 10-20 % puts the loaded mean below 3.40 V. upower then acts at 0 %. This is stricter than downstream. Downstream reports 0 only when its SOC is already below 1 % and VBAT < cutoff + 50 mV = 3.40 V on river; it never forces 0 from voltage alone at a higher SOC. The report notes the case only 'near 10 % at 1.5 A'. | major |
| The 76 -> 73 explanation conflicts with v1's own resume, so the probe fix (5) probably does not address the observed jump. v1 was loaded across the sleep. Its resume always reads STATUS2 and writes 0. If the good OCV came from that sleep, v1 consumed and cleared it, so STATUS2 had no pending good OCV at the reload, and neither the new probe check nor the IRQ handler would see one. STATUS2 is not stuck set either: across the later 41-minute sleep the counter carried on (-154640 -> -176370 uAh) instead of resetting, so no anchor happened at that resume. The consistent reading is a genuinely new good OCV between the reload and. Battery current was about 0 on USB, which is the 'awake on USB' S3 case from the research. That jump is then by design, and the probe change neither prevents nor causes it. The change is harmless (it writes STATUS2 = 0, the same write v1 does on each resume), but T0's pass criterion can fail by design. | major |
| The report's explanation of the 7 % sleep gap (30 s x 200 mA = 1.7 mAh of counter lag) is not supported by the log. The counter's own awake mean was about 50 mA over 3 h: -154640 uAh over 11060 s = 50.3 mA, and 19672 uAh over 1388 s = 51 mA. With that awake current the expected value is 30.6 mA x 2474.8 s + 43 s x 50 mA = 21.04 + 0.60 = 21.6 mAh, against 21.7 measured. Either the 23.4 mAh figure assumed the wrong awake current, or the counter under-counts awake by about 4x against the 192-281 mA the FIFO showed right after the earlier resume. The test plan should settle which. | minor |
| A resume sample can still count a sleep at awake current through the 'empty' path. If a resume finds no usable samples (whole = 0 with STATUS3 = 0 and acc_cnt = 0, or all slots 0x8000), f->last is left unchanged and the FIFO is restarted. The next 30 s awake window's mean is then multiplied by the whole sleep. This is also possible for sleeps between 614 and 691 s if STATUS3 wraps to the slot position instead of saturating at 8: whole = 0 then uses few slots plus an accumulator that contains the wake-up, and the accumulator is not dropped because acc_dropped needs whole. Both are rare and unverified: STATUS3 behaviour after a wrap is unknown. | minor |
| Before the first window (about 30 s after probe) the voltage rules use the instantaneous LAST_ADC_V. One sample under boot or reload load near empty can report 0 % and trigger upower. This applies only at low charge and for 30 s. | minor |
| Pre-existing (v1, not this round): on module removal, devm frees batt_info before the power supply is unregistered. A get_property(CAPACITY) in that window dereferences freed OCV tables. The test plan uses `modprobe -r qcom_qg`. | minor |
| The 'suspend always takes its sample, as downstream does' citation is slightly off. Downstream's suspend holds only when the real-time FIFO length passes a threshold (process_fifo); it is not unconditional. The prototype's unconditional SUSPEND and RESUME holds can come within 12 s of each other on short or aborted suspends. This is harmless in v1 terms, since the same hold bit was used, but it is not 'as downstream'. | minor |

Summary: this round is safe to try under the test plan as written, with the corrections below. Nothing here touches touch or the dts. With follow_current=0 the driver is v1 code. With it on, the only new PMIC write is STATUS2 = 0 once at probe, the same write v1 makes on each resume. The build claims hold: I rebuilt with W=1 myself, re-ran checkpatch on the final file, and quoted the output under confirmed. My main objection is to point (6). As implemented it does not achieve what it was for, and its 0 % rule can itself power the phone off early.

1. The 1 % floor is at or below upower's PercentageAction (2), so upower still powers off at 1-2 %. Raise the floor to 3 % (/etc/UPower/UPower.conf:67 on the desktop; the phone's config is unverified).
2. "0 % below 3.40 V regardless" fires on the 30 s loaded mean. With river's measured effective resistance of about 0.43 ohm (river3 log :24-29), a sustained load of about 0.64 A at 10 %, or about 0.76 A at 20 %, is enough to trip it. Downstream never forces 0 above 1 % SOC (ds/qg-soc.c:52-60). Gate the rule on the counted capacity (<= about 5 %) or compensate with mean_ua x R. Until then, add a stop condition: v_rule = 2 while the counted capacity is above 5 %.
3. The 76 -> 73 mechanism in the report is inconsistent. v1's resume reads STATUS2 and clears it (qcom_qg.c:1355-1357, :379). The later 41-minute sleep shows STATUS2 is not stuck. A fresh good OCV after the reload, with the battery at about 0 mA on USB, fits better. If so, the probe change neither prevents nor causes such a jump, and T0's "no jump" criterion can fail by design. Log the good-ocv IRQ count and voltage_ocv at T0, and record probe_good_ocv at one cold boot.
4. The "7 % gap = one poll of lag at 200 mA" explanation does not match the log. The counter's own awake mean was about 50 mA (154640 uAh / 11060 s); at that current the expected value is 21.6 mAh against 21.7 measured. The plan should independently check the awake current: last_mean_ua against current_now, with part of the run with the screen on.
5. Downstream's suspend hold is conditional (ds/qpnp-qg.c:3586-3593), so the prototype's unconditional suspend hold is not quite "as downstream".

Other residual risks: the empty-path and STATUS3-after-wrap cases can still charge a sleep at awake current (qcom_qg.c:573-603), so record `empty` and last_rt_len after one 10-11 minute sleep. The voltage rules use LAST_ADC_V for the first 30 s (:649-656). There is a pre-existing v1 use-after-free window on rmmod (:1269-1282 against power_supply_core.c:839-853).

I did not contact the phone and did not modify their worktree or the repo. My only outputs are under \<SCRATCH>/gauge-review/: build/, prep.log, ps.log, dtb.log. A copy of the river-gauge..river-gauge2 diff is at \<SCRATCH>/gauge-review-diff.txt.

