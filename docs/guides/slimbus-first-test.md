# River: first SLIMbus test (test kernel river6, not yet run)

Audio on river runs over SLIMbus between the ADSP and the Cirrus codec. This test brings up
only the SLIMbus controller (NGD) and checks that the codec answers on the bus. No codec driver,
no sound card, no spi_7, no amplifier, no audio. Local test work, not for submission.
Background: [audio research](../research/river-audio-haptics-2026-12-10.md).

| | |
| --- | --- |
| Kernel | `7.1.3-river6-g8d408a88a564`: Nura's tree (river-custom) plus the SLIMbus BAM and NGD nodes, the codec's SLIMbus device (`slim1fa,6360`), `CONFIG_SLIMBUS=m`, `CONFIG_SLIM_QCOM_NGD_CTRL=m`, and a local stub module that only asks the ADSP for the codec's bus address |
| Files | `artifacts/river/river6/` (sums in `artifacts/SHA256SUMS`). Boot image `ramboot-…img` (`6c0f2ce7…`): its command line blacklists `qcom_q6v5_pas` (the ADSP loader), `slim_qcom_ngd_ctrl`, `slim_laddr_test` and `qcom_stats`, so the phone first boots with the ADSP off |
| Patches | `src/patches/river-test6/` (branch `river-test6`) |
| Review | Safe to try with the corrected plan below |

## Why this order

The controller only comes up when it sees the ADSP start ("lpass" event), and it only sees
events after it has loaded. Normally the ADSP starts about 12 s into boot. So: boot with both
held back, load the controller, then start the ADSP. Each risky step is then a command someone
typed, and a reset can be tied to it.

## Steps (each command that changes state needs Alexander's yes; reads need none)

0. Copy the module folder to the phone (new folder `/usr/lib/modules/7.1.3-river6-g8d408a88a564/`),
   boot `river6` from RAM the hands-free way. Expect a healthy boot without audio DSP: the ADSP
   is not started. Remoteprocs present: `4080000.remoteproc` (modem) and `a204000.remoteproc`
   (Wi-Fi) running; no `adsp` yet.
1. **B1:** `sudo modprobe slimbus dyndbg=+p` (the bus core, with its debug messages).
2. **B2:** `sudo modprobe slim-qcom-ngd-ctrl dyndbg=+p` (the controller; it waits for the ADSP).
3. **C:** `sudo modprobe qcom_q6v5_pas` (starts the ADSP; the controller gets its start event).
   - **Pass for the controller-to-ADSP link:** `SLIM SAT: Rcvd master capability` in `dmesg`,
     and none of `SLIM QMI power request failed`, `capability exchange timed-out`,
     `SLIM: capability TX failed`.
   - `SLIM controller Registered` alone is **not** a pass: it is printed even when power-up failed.
   - Watch `/proc/interrupts` for the NGD interrupt (SPI 163) climbing while nothing happens, and
     for `irq …: nobody cared`: that is an interrupt storm and the controller will then fail
     silently.
4. **D (optional):** `sudo modprobe slim_laddr_test`. Pass: `laddr test: status UP … valid 1`, or
   the debug line `setting slimbus l-addr`. That proves the codec answers on SLIMbus.
   **Known cost:** each address query leaks a power reference, so after D the controller never
   powers down again and keeps a power vote on the ADSP until reboot. `rmmod slim_laddr_test`
   does not undo it; a reboot does. Sleep-current numbers in this boot are a different
   configuration in any case.
5. End: reboot. The phone comes back on Nura's own kernel.

**Not part of the plan:** stopping and restarting the ADSP through `/sys/class/remoteproc/` if the
controller reports a QMI timeout. It sends shutdown and power-up events to the modem and Wi-Fi
and may time out; it is a separate, higher-risk step, only with the phone otherwise idle and its
own yes.

## Build report

I built river6 and the build passed. It adds three things to river-custom and nothing else: the msm8953 SLIMbus BAM and NGD controller nodes (disabled in msm8953.dtsi, enabled for river), a slim@1 instance holding the CS47L35's SLIMbus device ("slim1fa,6360", reg <0 0>), and CONFIG_SLIMBUS=m plus CONFIG_SLIM_QCOM_NGD_CTRL=m. There is no codec driver, no sound card, no spi_7 and no CS35L41.

Two findings change the design. First, a SLIMbus device with no driver bound never gets a logical address. The NGD's own address step (notify_slaves) runs during power-up, before slim_register_controller creates the DT devices (qcom-ngd-ctrl.c:1184-1229 and 1283-1284 run before :1349; core.c:197-240). The only other address request is in slim_device_probe (core.c:73). So, beyond the brief, I added a separate, optional LOCAL TEST stub, slim-laddr-test.ko. It binds to slim1fa,6360, touches no codec register and logs the address the ADSP returns. It has no module alias, so it is only ever loaded by hand. Second, the ADSP is only started after the phone has booted, so the risky steps happen on commands someone types. The image to use blacklists qcom_q6v5_pas (the ADSP loader), slim_qcom_ngd_ctrl and slim_laddr_test, so the phone first boots with the ADSP off. Then three loads, one at a time: the NGD module, then the ADSP (this delivers the "lpass" start event the NGD needs, with no ADSP stop), then optionally the stub.

Nothing was run on the phone. No tracked file in the repo was changed and nothing was committed there.

### Device tree

The nodes are in msm8953.dtsi after lpass_codec, both status "disabled". The river dts enables them after &lpass.

slimbam: dma-controller@c104000
- compatible "qcom,bam-v1.7.0", qcom,controlled-remotely, reg <0x0c104000 0x2a000>, interrupts GIC_SPI 180 LEVEL_HIGH, #dma-cells 1.
- qcom,ee = <1>, from downstream slim-msm-ngd.c:1878 (dev->ee = 1).
- qcom,num-ees = <3>, UNVERIFIED. Downstream slim-msm.c's default security table lists three EEs: LPASS, apps, modem. The Fairphone 3 fork also uses 3. The value is only used in the range check at bam_dma.c:1181.
- num-channels = <23>, UNVERIFIED. qcom,apps-ch-pipes 0x600000 names pipes 21 and 22, so the BAM has at least 23 pipes; the FP3 fork uses 23.

slim_msm: slim-ngd@c140000
- compatible "qcom,slim-ngd-v1.5.0", UNVERIFIED: downstream says only "qcom,slim-ngd".
- reg <0x0c140000 0x2c000>, interrupts GIC_SPI 163 LEVEL_HIGH.
- dmas <&slimbam 3>, <&slimbam 4>, "rx"/"tx", UNVERIFIED. These are msm8996's and the FP3 fork's values; downstream reads the message-queue pipe from NGD_STATUS at runtime (slim-msm.c:998 and :1058, tx = rx + 1).

Recorded but not used by the mainline driver: downstream qcom,ea-pc 0x200 and cell-index 1.

No clocks, power-domains or iommus. The downstream node (DS msm8953.dtsi:830-841) has none, the ADSP powers the block on the QMI request, and msm8953's apps_iommu (msm8953.dtsi:2067-2105) has no SLIMbus context. msm8996's slimbam has none either.

River dts: slim@1 { reg <1> } holds codec@0,0 { compatible "slim1fa,6360"; reg <0 0>; }. This comes from downstream elemental-addr [00 00 60 63 FA 01], decoded the same way as WCD9335's "slim217,1a0" reg <1 0>; it is UNVERIFIED on hardware.

A child without a driver is allowed. slimbus.yaml requires only compatible and reg, with additionalProperties true. The core creates the device from the DT node without any driver (core.c:197-240), named "1fa:6360:0:0". But see the summary: with no driver bound, no address query is ever sent.

The compiled sdm632-motorola-river.dtb contains both nodes with status "okay" and the codec child; I checked this with dtc.

### Load order

Chosen: a variant of (c). The ADSP loader and the NGD are both blacklisted at boot, then loaded by hand in this order: NGD, then ADSP, then the optional stub.

Why it has to be this order:
- The NGD controller comes up only on an "lpass" SSR AFTER_POWERUP event or a PDR "up" event (qcom-ngd-ctrl.c:1468-1488). The PDR lookup at :1656 needs a pd-mapper; CONFIG_QCOM_PD_MAPPER is unset.
- The SSR notifier only sees events that happen after it registers. msm8953's ADSP uses msm8996_adsp_resource (qcom_q6v5_pas.c:1540), with auto_boot = true and ssr_name "lpass" (:1016-1028). It boots as soon as qcom_q6v5_pas probes, about 11.8 s into a normal boot (2026-12-09 dmesg:523).
- qcom_register_ssr_notifier("lpass") creates the subsystem entry by name even if the remoteproc does not exist yet (qcom_common.c:374-423). qcom_add_ssr_subdev looks up the same entry (:507) and sends AFTER_POWERUP from ssr_notify_start (:455-464).
- So loading the NGD module first and then qcom_q6v5_pas gives the NGD a clean first ADSP power-up, with no ADSP stop.
- qcom_q6v5_pas is not in the initramfs (it loads from the root filesystem), and no module depends on it (modules.dep). The cmdline modprobe.blacklist stops udev alias loading only; a by-name modprobe still works, as qcom_stats did on river3.

What happens at each stage:
- At boot, the only new thing is the BAM probe, because bam_dma is built in. With controlled-remotely, num-ees and num-channels all given and no clock, probe reads no BAM register: it only reads DT (bam_dma.c:1244-1277), and bam_init skips its reads and the reset (:1170-1191). It does request SPI 180 (:1305). The reviewer's hazard is that bam_dma_irq reads registers before pm_runtime_get_sync (:888-900). It can only fire if the apps-EE line asserts while the ADSP has LPASS off. That cannot be moved to a manual command while bam_dma=y, but it is the only new thing at boot: a reset during this boot points at the BAM node alone. Mainline msm8996 has its slimbam probed on every boot in the same way (msm8996.dtsi:3518-3527, no status "disabled").
- Step 1, NGD load: platform probe, IRQ SPI 163 requested with NO_AUTOEN and enabled at the end of probe. The handler returns before any register read while the device is runtime-suspended (qcom-ngd-ctrl.c:766-769). The step registers the QMI lookup for service 0x301, the PDR lookup and the SSR notifier. It touches no hardware register.
- Step 2, ADSP load: the ADSP boots exactly as on every normal boot. Then: AFTER_POWERUP, the up worker waits up to 1 s for the ADSP's SLIMbus QMI service (:1457), QMI select-instance, QMI power-on (:1184), NGD register writes, BAM channel allocation, capability exchange, slim_register_controller. After 100 ms idle it runtime-suspends: DMA released and a QMI power-off request (:1719-1735).
- Step 3, stub load (optional): the core sends ADDR_QUERY to the ADSP manager (qcom_slim_ngd_get_laddr, :1089-1129).

What else depends on the ADSP: in this tree only the APR/q6 audio services hang off the lpass SMD edge (msm8953.dtsi lpass node: apr with q6core, q6afe, q6asm, q6adm, q6mvm, q6cvs, q6cvp). The river dts enables &lpass but no sound card, and the research found no sensor hub. Modem (qcom_q6v5_mss) and Wi-Fi (qcom_wcnss_pil) are separate remoteprocs and do not need the ADSP. Nura's q6voiced may log errors while the ADSP is off (unverified).

Rejected:
- (a) initramfs: everything would happen automatically at about 12 s, not on a command.
- (b) restarting a running ADSP: needs a stop that tears down APR and sends sysmon events to the modem and Wi-Fi. It is kept only as the fallback if the order goes wrong.

### Configuration

Base is src/config-7.1.3-msm8953. Kept from river1: BATTERY_QCOM_QG=m, LEDS_QCOM_FLASH=m, LOCALVERSION_AUTO=y, LOCALVERSION="-river6". Added: CONFIG_SLIMBUS=m, CONFIG_SLIM_QCOM_NGD_CTRL=m, and CONFIG_SLIM_LADDR_TEST=m (the local stub). Kconfig check (drivers/slimbus/Kconfig): SLIM_QCOM_NGD_CTRL depends on HAS_IOMEM, DMA_ENGINE (=y, config:5544), NET (=y, :1096), QCOM_RPROC_COMMON (=m, :5896, so the NGD can only be a module) and ARCH_QCOM (=y, :361). It selects QCOM_QMI_HELPERS and QCOM_PDR_HELPERS, both already =m. QCOM_BAM_DMA=y (:5562) and QRTR_SMD=m (:1597) were already present. CONFIG_QCOM_PD_MAPPER stays unset (:5971). I confirmed all of these in the resulting \<SCRATCH>/out-river6/build/.config.

### Build

Run 1 was stopped by me before modules_install, so I could add the stub commit; it produced nothing used.

Run 2:
- Command: `build-test-kernel.sh <SCRATCH>/linux -river6 <SCRATCH>/out-river6 -m SLIMBUS -m SLIM_QCOM_NGD_CTRL -m SLIM_LADDR_TEST`
- Exit: rc=0
- Output: "warnings: drivers/power/supply/qcom-smbchg.c:1126:13: warning: variable 'ret' is uninitialized when used here [-Wuninitialized] / release 7.1.3-river6-g8d408a88a564 / modules: 101 copied for 99 names". That warning is in a file Nura's tree already has; it is the only warning in build.log, and none mentions slimbus or the new nodes.

Then I ran river-ramboot-image.sh myself with the extended blacklist. Its output: "image \<SCRATCH>/out-river6/img-manual/ramboot-7.1.3-river6-g8d408a88a564.img / sha256 6c0f2ce7937688a2652d84193a3fea7fa6142de1233d5ae51bdb52cda2648508".

The release has no -dirty suffix: the worktree was clean at build time. I also checked the dtb with dtc, the .config and modules.dep/modules.alias. Nothing was booted.

### Open issues

- The BAM IRQ (SPI 180) is requested at boot by built-in bam_dma, so it cannot be tied to a manual command without making QCOM_BAM_DMA a module, which would change the rest of the boot. Probe reads no BAM register; the residual risk is a spurious apps-EE interrupt while LPASS is off. That risk is unverified, and mainline msm8996 carries the same exposure.
- A driver-less SLIMbus child never gets a logical address in this driver version: notify_slaves runs before slim_register_controller creates the DT devices. To reach the goal I added a local stub slim_driver (slim-laddr-test.ko), which goes slightly beyond 'no driver'. It touches no codec register, has no module alias and is blacklisted; leave it unloaded to keep the test strictly driver-less.
- Unverified DT values: qcom,num-ees 3 and num-channels 23 (from the FP3 fork; downstream only supports EEs >= 2 and pipes >= 23), the NGD v1.5.0 register offsets, message-queue pipes 3/4 (downstream reads them from NGD_STATUS at runtime), and the codec's reg <0 0> decode.
- The up worker waits only 1 s for the ADSP's SLIMbus QMI service and does not retry. Whether river's ADSP firmware opens IPCRTR on the lpass SMD edge at all is unknown; the 2026-12-09 boot log shows no evidence either way.
- The codec is not powered or reset by Linux (no Madera driver; GPIO 68 and DCVDD untouched), so a failed address query cannot tell 'codec in reset' from 'SLIMbus not working' unless the capability exchange succeeded.
- Whether Nura runs a userspace pd-mapper is unknown (check A9). If one runs, a PDR 'up' could also fire and the up worker could run twice (possible duplicate-registration error).
- With qcom_q6v5_pas blacklisted, Nura userspace audio pieces (q6voiced, pipewire) may log errors until step 2. This is not checked against Nura's rootfs.
- The default image from build-test-kernel.sh (out-river6/img/...cdc9da5a...) must not be used for this test, because it lets the ADSP and the NGD autoload at boot.
- Not booted: no runtime result exists yet. The modules folder still has to be copied to the phone (a write that needs a yes) for a full boot.

## Review: safe-to-try-with-plan

| Finding | Severity |
| --- | --- |
| The test plan's success criterion is too weak. "SLIM controller Registered" is printed even when the power-up fails, so it does not prove that the NGD talks to the ADSP over SLIMbus. | major |
| Every address query leaks a runtime-PM reference, so after step D the NGD never suspends and the QMI power-on vote to the ADSP is held for the rest of the boot. The plan says the opposite: it describes a 100 ms power-off after each query, and gives 'rmmod slim_laddr_test' as the undo. | major |
| Step B cannot be run as written. The first modprobe already loads slimbus as a dependency without dyndbg. The second 'modprobe slimbus dyndbg=+p' then does nothing, so the 'setting slimbus l-addr' dev_dbg (core.c:458-460, in slimbus.ko) stays off. The plan offers two variants for one yes. | minor |
| NGD IRQ storm risk is not monitored. While the NGD is runtime-suspended, the handler returns IRQ_NONE without clearing anything. On a level-high line that repeats until the spurious-IRQ detector disables IRQ 163 ('nobody cared'). After that the NGD fails silently. NGD_INT_EN is never cleared on suspend. | minor |
| Check A3's expected names are wrong. Nura's remoteprocs are named '4080000.remoteproc' (modem) and 'a204000.remoteproc' (wcnss), not 'modem' and 'wcnss'. Only the ADSP is named 'adsp', after sysmon_name. | minor |
| Several config line citations are off. | minor |
| Under the lab's rules the image and module folder live only in a scratch directory. Booting needs a copy under artifacts/river/ with its SHA-256 recorded, like river1-5 (next-session.md section 4). The build step was correctly not allowed to write there, but the plan does not say this step is needed. | minor |
| The residual BAM hazard at boot is real but small, and the report describes it accurately. There is one extra mitigation the report missed: after the first runtime suspend, bam_free_chan clears the apps-EE IRQ masks for pipes 3/4. That happens before the QMI power-off, so the line should stay quiet while LPASS is collapsed. | minor |
| Running the fallback remoteproc stop/start in the 'QMI wait timeout' case has side effects beyond APR. Sysmon sends shutdown and powerup events for 'adsp' to the modem and to Wi-Fi. If the ADSP does not ack the stop, remoteproc logs a timeout. The plan should treat this as its own higher-risk step, run only with the phone otherwise idle. | minor |

Verdict: safe to try with a corrected plan. The kernel, dtb, config and boot image are what the report claims. The chosen order is sound: blacklist qcom_q6v5_pas and slim_qcom_ngd_ctrl, boot healthy, then modprobe the NGD first and the ADSP second. Code trace: qcom_common.c:374-423/455-464/497-515, qcom_q6v5_pas.c:1015-1027/1540, qcom-ngd-ctrl.c:1481-1484. The only new thing at boot is the built-in BAM probe, which reads no register (bam_dma.c:1170-1191, 1244-1291). No kernel rebuild is needed. Fix the test plan before asking for any yes:

1. Step B, one command per yes:
   (B1) sudo modprobe slimbus dyndbg=+p
   (B2) sudo modprobe slim-qcom-ngd-ctrl dyndbg=+p
   Or keep one modprobe and afterwards run: echo 'module slimbus +p' | sudo tee /sys/kernel/debug/dynamic_debug/control
   Drop the '&& modprobe slimbus' form.

2. Step C success criteria. Replace "Registered after timeouts is fine" with:
   - PASS for the NGD-to-ADSP link: 'SLIM SAT: Rcvd master capability' (needs the BAM RX pipe and the ADSP framer), with no 'SLIM QMI power request failed', 'capability exchange timed-out' or 'SLIM: capability TX failed'.
   - 'SLIM controller Registered' alone proves only that QMI select-instance worked. It is printed even when the power-up failed (qcom-ngd-ctrl.c:1305-1323, 1340-1355).
   - If capability timed out but the master capability arrived, record it as partial.
   - Proof that the codec answers is only step D's 'laddr test: status UP ... valid 1' or the dyndbg 'setting slimbus l-addr' line.

3. Step D side effects. A successful or -ENXIO address query leaks a runtime-PM reference (qcom_slim_ngd_xfer_msg_sync, qcom-ngd-ctrl.c:917-944, no put on success). After step D the NGD stays awake and the QMI power-on stays asserted until reboot or ADSP stop. 'rmmod slim_laddr_test' does not undo it. Say so in the plan. Do not suspend the phone in this boot. Treat any current measurement after step D as LPASS-SLIMbus-on.

4. Check A3: expect '4080000.remoteproc' and 'a204000.remoteproc' (from the 2026-12-09 dmesg:520-527) and no 'adsp'.

5. Add NGD IRQ monitoring after B and C: grep -E 'slim-ngd|bam_dma' /proc/interrupts, and dmesg | grep -E 'Interrupt received while suspended|nobody cared'. A climbing count or 'nobody cared' on IRQ 163 means the NGD IRQ was disabled (handler returns IRQ_NONE while suspended, :767-770). Stop there.

6. Mark the fallback remoteproc stop/start as a separate, higher-impact yes. It sends sysmon shutdown/powerup events to the modem and Wi-Fi as well as restarting APR. Run it only if 'QMI wait timeout' appears. The 1 s wait at :1457 has no retry.

7. Before any boot, copy img-manual/ramboot-7.1.3-river6-g8d408a88a564.img to artifacts/river/ and record sha256 6c0f2ce7937688a2652d84193a3fea7fa6142de1233d5ae51bdb52cda2648508. Never use img/ (cdc9da5a...).

8. Fix the config citations (PD_MAPPER is at .config:5965) and lower the 'v1.5.0 offsets UNVERIFIED' note: the offsets match downstream (slim-msm-ngd.c:42-60 vs qcom-ngd-ctrl.c:27-44, 109-112). Pipes 3/4, num-ees 3 and num-channels 23 stay unverified. num-ees and num-channels only gate the probe range check, and wrong pipes would show up as no 'Rcvd master capability'.

What I could not verify here: whether river's ADSP opens IPCRTR and publishes QMI service 0x301 within 1 s, and whether Nura runs a userspace pd-mapper (check A9 covers it). Downstream files read: \<SCRATCH>/rev6dl/{ds-msm8953.dtsi,slim-msm.c,slim-msm-ngd.c}. Unpacked image and decompiled dtb: \<SCRATCH>/rev6/. No phone was contacted, and nothing in the repo or the kernel clone was changed.
