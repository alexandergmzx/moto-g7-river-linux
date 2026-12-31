# Moto G7 (river): worklist

What is done and what is left on the G7, kept current. Tick items as they close and link the
evidence. Priority (2026-12-17): **charging and daily use first**. Plasma Mobile evaluation dropped and Mobian paused on 2026-12-17 (Phosh stays; see Closed). Two-way call audio and live call testing come later, when SIM credit is available; the fingerprint reader's TrustZone route (desk research only) comes last.

**Next hands-on session:** [next-session.md](next-session.md) (short list, replaced each time).
**Feature roadmap** with the current charging checklist and scope decisions:
[feature-roadmap.md](../../docs/feature-roadmap.md); audio in detail: [audio-plan.md](../../docs/guides/audio-plan.md).

Details per item: [device.md](device.md) (state, timeline), [fixes/README.md](fixes/README.md)
(what is installed on the phone), [research notes](../../docs/research/river-subsystems-2026-12-10.md)
(hardware, mainline status, tests, upstream route per subsystem),
[open questions after the first test kernel](../../docs/research/river-open-questions-2026-12-10.md)
(charging, fuel-gauge percentage, touch/panel ordering, reboot reasons; verified research),
[kernel prototypes and reviews](../../docs/research/river-prototypes-2026-12-10.md)
(charger driver: the river2 build never ran, a river29-based build ran supervised pulses on 2026-12-15; sleep statistics and gauge following the current: tested on river3; touch following the panel: tested on river7),
[docs/upstream/](../../docs/upstream/README.md) (how each project takes contributions).

Legend for effort: **config** (settings only) · **dts** (device tree only) · **dts+drv** (device
tree plus a change to an existing driver) · **port** (port or revive a driver) · **new** (new
driver) · **n/a** (not feasible or no hardware).

## Safety notes for all work below

- Never read or dump GPIO 96-99 (TrustZone, fingerprint SPI); no `/sys/kernel/debug/gpio` or
  pinctrl dumps. Motorola's tree also lists GPIO 0-3 and 135-138 as TrustZone
  (`qcom,tz_gpio`). For 135-138 (spi_7, the audio codec) the same downstream device tree drives
  the bus from Linux on every river variant, so source says Linux owns it; that contradicts
  Motorola's own list. **Tested 2026-12-10: the spi_7 controller probes and reads its registers
  from Linux without any fault ([log](logs/2026-12-10-river5-spi7-bus.txt)).** GPIO 0-3 stay off limits.
- Follow the [standing River authorization](approvals/README.md) for routine work,
  supervised experiments and recovery. Use `scripts/flash.sh` for approved flashing.
- Keep the stock files (`.orig`) and the backup (`backups/river/2026-12-10-fetch/`, copy it
  to a second disk).

## Done

### Unlock, install

- [x] Screen: replaced BOE panel; checks on stock Android; sensor list saved
  ([logs/2026-12-09-android-sensors.txt](logs/2026-12-09-android-sensors.txt))
- [x] Bootloader unlocked with Motorola's code (2026-12-09); `securestate: flashing_unlocked`
- [x] Identity confirmed: `product river`, XT1962-4, A/B with slot a active; both fastboots
  documented ([device.md](device.md#the-two-fastboots))
- [x] Images verified: official v26.12 `.xz` against the published SHA-256; lk2nd image equal
  to the download; DTBO equal to GitHub's digest ([images/SHA256SUMS](../../images/SHA256SUMS))
- [x] `dtbo_a` and `boot_a` (lk2nd) flashed from Motorola fastboot; Motorola refuses `userdata`
  ("flash permission denied"); `system_a` (2.95 GB) too small for the 3.25 GB rootfs
- [x] Rootfs flashed to `userdata` from lk2nd's fastboot; Nura v26.12 Phosh boots
- [x] Full partition backup: 58 partitions, 495 MB, read twice and identical, `persist` passes
  `e2fsck` ([backups.md](../../docs/guides/backups.md))

### Access without touch

- [x] SSH-enabled image built from the official one (sshd on, key only) and
  flashed; SSH by key works ([guide](../../docs/guides/shell-without-touch.md))
- [x] Initramfs debug-shell route evaluated: not usable on this image as shipped (`telnetd` is
  inside `busybox-extras` without a link). 2026-12-10: works in a RAM-booted image that adds the
  link (`scripts/river-ramboot-image.sh --debug-shell`), telnet 172.16.42.1.

### Fixes on the running system (`scripts/river-apply-fixes.sh --check`: all present on Nura's own kernel)

- [x] Fix 1, Wi-Fi: river's `WCNSS_qcom_wlan_nv.bin` from `vendor_a`
- [x] Fix 2, modem: rmtfs `-S a` for Motorola's `fsg_a`/`fsg_b`; crash loop gone
- [x] Fix 3, modem: Motorola per-phone files for tqftpserv; modem online, IMEI matches the
  bootloader's
- [x] Fix 4, touch: the BOE panel's Himax HX83112A at 0x48 found (`Unknown product id: 83112a`),
  driver patched, device-tree node added; 1,246 positions in 45 s, no checksum errors;
  survives reboot ([fixes/README.md](fixes/README.md)). Used only when Nura's own kernel (third
  boot entry) boots; river29 and river26 have their own himax_hx83112b driver.

### Verified on the phone

- [x] Wi-Fi: scan, join, ping, HTTPS
- [x] LTE data: 20/20 ping, about 13 Mbit/s on band 7; 3G 0.49 MB/s; 2G registers without data
  ([device.md, Network](device.md#network-telcel-measured-2026-12-09-indoors-weak-reception-spot))
- [x] Bands: LTE 1/2/3/4/5/7/12/17/28/66 (all of Telcel's 4/7/66), WCDMA 1/2/4/5/8, GSM quad-band
- [x] SMS sent and received (own number, lands in Chatty); a line without credit gets RP cause 21
- [x] Voice call connects (`*264` went active); sound since riverX18, see Audio, Voice calls
- [x] SIM: PIN handling, swap needs a reboot, APN `internet.itelcel.com`
- [x] Bluetooth controller up (`hci0`, powered)
- [x] GPU Adreno 506 running with its firmware; display and backlight work
- [x] microSD detected (`mmcblk0`, 119 GB)
- [x] USB device mode with networking; CPU frequency scaling 614-1804 MHz; thermal zones present

### Repository

- [x] Restructured: privacy split and pre-commit hook, binaries out, licenses, docs imported,
  guides, upstream notes, `flash.sh` with 44 tests, `river-apply-fixes.sh`, README
- [x] Research recorded: IMU wiring (SSC buses, no sensor hub), upstream routes and AI
  policies, the remaining subsystems ([notes](../../docs/research/river-subsystems-2026-12-10.md))

## Left to do

### Track 0: keep what works

- [x] **Touch survives package upgrades** (done 2026-12-10: patched dtb also in `/boot/dtbs/qcom/`, `--check` covers both). boot-deploy copies the stock
  `/boot/dtbs/qcom/sdm632-*.dtb` to `/boot` on firmware, udev or deviceinfo upgrades, not only
  kernel upgrades. Install the patched dtb at `/boot/dtbs/qcom/sdm632-motorola-river.dtb` too
  (stock kept as `.orig`); make `river-apply-fixes.sh` check both paths. **config**
- [x] **Upgrade routine:** written down in [upgrading-river.md](../../docs/guides/upgrading-river.md) (2026-12-10; the kernel package owns `/boot/dtbs/qcom/sdm632-motorola-river.dtb`, so a kernel upgrade overwrites it directly). Before `apk upgrade`, run `apk version -l '<'`; hold
  `linux-postmarketos-qcom-msm8953` until the touch module can be rebuilt; after any upgrade
  and reboot run `scripts/river-apply-fixes.sh --check`. Document in the guides. **config**
  2026-12-10: 15 upgrades pending (Python, wpa_supplicant, sudo-rs, stevia, libs); no kernel,
  firmware, udev or deviceinfo package, so they would not recopy the dtb ([log](logs/2026-12-10-platform-readonly.txt)).
- [ ] **Recovery from a bad device tree** tested once: what happens if `/boot`'s dtb does not
  boot, and how to get back (lk2nd fastboot, re-flash the `-sshd` image, re-apply fixes).
- [ ] **Second backup copy** of `backups/river/2026-12-10-fetch/` on another disk.

### Track 1: daily use (priority)

#### Battery and charging

- **Never boot draft PR #239's `qcom_smbx` charger code on river:** it writes the float voltage
  in SMB2 encoding, which on the PMI632 means about **4.82 V** instead of 4.4 V (overcharge).
- [x] Battery voltage today, without a driver: PMI632 ADC `vbat_sns` (read-only): 4.08 V on
  USB, 2026-12-10 ([log](logs/2026-12-10-battery-gpu-baseline.txt)).
- [x] Charging baseline without a driver (read-only), 2026-12-10. Plugged: VPH_PWR 4.21 V
  above VBAT 4.08 V, USB 5.01 V, battery current about 0 (the charger feeds the system).
  Unplugged: VBAT 3.99 V falling to 3.90 V, VPH below VBAT, USB 0.009 V; the charger
  temperature channel reads 377 °C without USB (meaningless then).
- [x] **Why the battery does not charge under Linux** (2026-12-10, [log](logs/2026-12-10-charging-and-sleep.txt)): the PMI632 charger is
  in its DISABLE state with the charge-enable bit off from the first seconds of a boot; USB
  only feeds the system. Limits left in the chip: 4.20 V, 1 A, 500 mA input. Motorola's
  fastboot does charge ("Battery OK (Charging)", +44 mV in 10 min).
- [x] Charging step 1, the charger timer's second stage with charging off
  ([record](approvals/river29-watchdog-bite.md)): done 2026-12-20. A pet restarts the count; no reset
  and no register change when it runs out. Open: the check that Motorola's fastboot still charges.
- [x] Charging step 2, hardware cutoff with a charging pulse
  ([record](approvals/river29-watchdog-cutoff.md#runs-of-2026-12-23)): **passed 2026-12-23**, twice. The chip stopped
  the battery current 8.4 to 8.6 s after the bark, before any software stop. The two tries of 2026-12-20 were
  stopped by the test's own USB ADC reads.
- [x] First long charge under Linux ([record](approvals/riverX13.md#outcome-of-run-3-2026-12-23)): **passed 2026-12-23**
  on riverX13 from RAM, 58 min at about 292 mA, 3.814 V to 3.889 V at rest, no stop.
- [x] Automatic charge by the controller ([record](approvals/riverX13-controller-charge.md)): **passed 2026-12-24** on riverX13 from
  RAM, 148 mAh, stopped by itself, off for 30 min after. The first try charged again after 11 min; it now starts again only
  below 4.03 V. The restart with the cable left in passed twice.
- [x] Unplug and replug during an automatic charge ([record](approvals/riverX13-replug.md)), 2026-12-24: off within 1 s of the pull, a new charge by itself 133 s after the replug.
- [x] **Automatic charging installed on riverX15** ([record](approvals/riverX15-charging.md#outcome)), 2026-12-24: kills, a sleep, a restart and an
  emergency restart during a charge passed, charging off each time.
- [x] Its checks by hand, 2026-12-26: Power held during a charge (reset after about 11 s, charging off), asleep and woken by the cable, one start of riverX12 ([record](approvals/riverX15-charging.md#outcome)).
- [ ] Left of test 4: off over a power-off, in round `leave`.
- [ ] Short current dips while charging (single samples, down to 145 mA): most likely short peaks in the phone's own draw at the
  500 mA input limit, not proven. Settle it with a faster read-only log during the next supervised charge.
- [x] Charging step 3, what a reset leaves in charge enable ([record](approvals/river29-charge-reset.md#outcome-of-2026-12-23)), 2026-12-23: off after a crash and after a
  restart, one run each, cable pulled right after the reset.
- [x] Restart with the cable left in: passed on riverX13 and, in the middle of a charge, on riverX15, 2026-12-24.
- [x] Charging step 4, voltage, temperature and cable stops ([record](approvals/river29-charge-stops.md#outcome-of-2026-12-23)), 2026-12-23: the driver stopped the charge in
  each case, with lowered limits.
- [ ] Charging step 5, first full charge ([design](../../docs/research/river-charger-steps-4-5-design.md)):
  the driver's [hardware dead-man](../../docs/research/river-charger-hardware-deadman.md) is
  written and host-tested, off by default. It needs the results of steps 1 and 2, and a proof
  pulse that is not designed yet.
- [ ] Automatic charge control ([design](../../docs/research/river-charge-controller-design.md)): first version written, reviewed and
  tested on the PC against a made-up phone (2026-12-23). First run on the phone without charging passed on 2026-12-24
  ([record](approvals/riverX13-controller.md)), cable out and back included; a sleeping PC is still to check. Steps 3 and 4 have passed. On an awake PC the phone's
  USB state reads as the design expects; a sleeping PC and a wall charger are still to be checked.
- [x] Low-battery guard: [installed 2026-12-24](approvals/river-lowbatt.md#outcome), limit 3.75 V at rest. Open: a power-off straight from sleep, and going back to sleep on battery.
- [x] Root filesystem backup with `scripts/river-rootfs-backup.sh`
  ([guide](../../docs/guides/backups.md)): **done 2026-12-19**, 1.8 GB, 159,762 entries. Still one copy:
  a second disk is needed before any install.
- [x] Bad-boot drill passed 2026-12-20 ([record](approvals/river-bad-boot-drill.md#outcome)); riverX12 was then
  installed instead of riverX07. lk2nd never tries a second boot entry by itself, so the way
  back is SSH or river29 from RAM.
- [ ] Upgrade drill: read-only check (`scripts/river-apply-fixes.sh --upgrade-check`) and
  [guide](../../docs/guides/upgrading-river.md) ready. First run on the phone 2026-12-19: boot menu
  fine, 19 upgrades pending, none a kernel; it says STOP only because the kernel package is not held.
  Next: the kernel hold, then the drill.
- [ ] **Until a charger driver exists, charge in Motorola's fastboot:** `sudo reboot bootloader`,
  later `fastboot reboot` ([guide](../../docs/guides/river-fastboot-topup.md)). The charger driver is the first daily-use item.
- [x] **riverX15 installed as the daily kernel, 2026-12-24** ([record](approvals/riverX15-daily.md#outcome)), riverX12 second. Charging with the system comes next.
- [x] **riverX12 installed as the daily kernel, 2026-12-20** ([record](approvals/riverX12-daily.md#outcome)), river29
  second. Open: the checks by hand after the install, the trial period, and adapting the test tools that expect
  river29 after a restart.
- [x] Next daily kernel, candidate [riverX12](approvals/riverX12.md), which is [riverX07](approvals/riverX07.md) with one gauge fix: river29 plus FM, the
  Madera suspend fix, touch that follows the panel, and a percentage that follows the current.
  Hands-free run from RAM passed 2026-12-19 except for the limit of the FM sound check
  ([outcome](approvals/riverX07.md#outcome)). Endurance run of 10 hours passed 2026-12-20 on riverX07; riverX12 passed its acceptance run and 126 minutes of endurance, with one restart hang. Next: a short unplugged run, then touch and speaker by hand. Installing it needs its own yes.
- [x] Custom kernel built and booted from RAM, 2026-12-10 ([log](logs/2026-12-10-river1-testkernel.txt)):
  branch `river-custom` on `v7.1.3-r0` (QGauge, PMI632 flash, HX83112A, river dts), Ubuntu
  clang 18, release `7.1.3-river1-g29dc0087d85a`; boot image from
  `scripts/river-ramboot-image.sh`, started with lk2nd's `fastboot boot`; nothing written to a
  partition. Full Nura runs on it (Wi-Fi, modem, GPU, touch, no failed units). Guide:
  [custom-kernel.md](../../docs/guides/custom-kernel.md).
- [ ] Later: an installable package (pmbootstrap, local pmaports fork) to replace the
  hand-installed `/boot/river29` entry. River29 is the daily kernel without one since
  2026-12-12. Needs `pmbootstrap` installed. **config**
- [x] Fuel gauge works in the test kernel (2026-12-10, [log](logs/2026-12-10-river1-testkernel.txt)): Val Packett's QGauge series v1,
  river battery node (3000 mAh, 3.4-4.4 V) with the ATL OCV tables. Phosh and upower show
  79 %, 4.09 V, 27 °C; on battery the current reads -250 to -390 mA. **dts+drv**
  - [ ] Limit of v1: the percentage is an OCV lookup only (power-on, or the PMIC's resting
    sample); it does not follow the current, so it stands still while the phone is awake.
    Local prototype tested 2026-12-10 on river3 ([log](logs/2026-12-10-river3-sleep-current.txt)): with `follow_current=1` the
    percentage follows a charge counter built from the PMIC's own samples; over 3 h awake and a
    41-minute sleep it agreed with the independent measurement within about 7 %. Branch
    `river-gauge`. Tested 2026-12-10: **no resting sample in 55 min of s2idle**, so the percentage is frozen
    after boot ([log](logs/2026-12-10-charging-and-sleep.txt)). Needs the driver to configure the PMIC's rest detection or to count
    charge; feedback for the series. 2026-12-18: on the
    touch-gauge kernel the counter stayed within 2-6 % of a 1 s current log ([log](logs/2026-12-18-unplugged-and-handson.txt)); riverX07 carries it.
  - [x] OCV tables converted, both variants (ATL and SCUD), checked with `dtc` (2026-12-10):
    `fixes/dt/river-battery-jg30-*-ocv.dtsi`.
  - [x] Which battery is fitted: **ATL** (Motorola fastboot `getvar battid` = SB18C34004,
    2026-12-10; no need to open the phone).
- [x] Battery temperature: the ADC5 `BAT_THERM_100K_PU` patch and `channel@4a` give 27-31 °C;
  the fuel-gauge node needs `io-channels`/`io-channel-names = "batt-therm"` (2026-12-10). **dts+drv**
- [ ] Charger: SMB5 series for `qcom_smbx` plus a PMI632 entry with the PMI632 float-voltage
  encoding (3.6 V + 10 mV per step; PR #239's entry is wrong, see above). **dts+drv**
  2026-12-10: local driver written on branch `river-charger3` (seven backports, SMB5 v4, a
  PMI632 entry that writes nothing unless armed, charges only while userspace confirms every
  20 s, trips on voltage and temperature, and restores every register on unload); two review
  rounds. The original river2 build was never run. On 2026-12-15 a
  river29-based build delivered two supervised charging pulses up to
  360 mA. Manual stop and the software timeout both cleared charge
  enable. All 25 saved register values matched after unload.
  Hardware cutoff, charge termination and thermal protection remain
  open. See the [test record](approvals/river29-charging-pulses.md) and the historical
  [first-test guide](../../docs/guides/charger-first-test.md).
- [ ] Tests: percentage in Phosh and `upower -d` (done: shown, 79 %); temperature plausible
  (done); discharge current (done). Open: charging state and current (needs the charger
  driver), behaviour over a full cycle, whether a reboot keeps the learned capacity
  (`charge_full` read 3047 mAh from the PMIC's memory on first load).
- [ ] Upstream: `Tested-by` on the QGauge and SMB5 series from river (kernel lists; disclosure).

#### Audio (weeks; river uses a Cirrus codec over SLIMbus, unlike other msm8953 phones)

- [ ] Do **not** enable the generic msm8953 codec (`audio-codec@f000`): it is not wired on river,
  and its pins collide with river's: GPIO 68 is the CS47L35 reset, 63 and 94 the amp's IRQ and
  reset.
- Research 2026-12-10 ([audio/haptics research](../../docs/research/river-audio-haptics-2026-12-10.md)): the full map (codec on spi_7 at 26 MHz, reset GPIO 68, IRQ 46,
  32 kHz clock on PM8953 GPIO 6; amp at i2c_2 0x40 fed from the codec's AIF1; SLIMbus NGD at
  `0xc140000` with BAM at `0xc104000`; no MI2S path to the codec, so no shortcut around
  SLIMbus). Missing in mainline: Madera SLIMbus stream glue (new code), Madera jack detection,
  the NGD `disable_stream` fix (in master, not in 7.1.3), and the NGD only comes up if its
  module loads before the ADSP boots. Done: NGD on river6, codec on river9.
- [x] Kernel config in the custom kernel: `SLIMBUS`, `SLIM_QCOM_NGD_CTRL`, `MFD_MADERA`,
  `MFD_MADERA_SPI`, `MFD_CS47L35`, `SND_SOC_CS35L41_I2C`; `SND_SOC_CS47L35` is a hidden symbol
  and needs a `select` from the machine driver. **config**
  **Done** (river9 onward; daily kernel river26, then river29 since 2026-12-12).
- [x] **SLIMbus controller up, 2026-12-10** (test kernel river6, [log](logs/2026-12-10-river6-slimbus.txt)): NGD at `0xc140000` and BAM
  at `0xc104000` exchange capabilities with the ADSP; load the NGD module before starting the
  ADSP. **The codec answers on SLIMbus**: `1fa:6360:0:0` got logical address `0x8a`. Earlier plan: SLIMbus controller nodes for msm8953 (NGD at `0xc140000`, BAM at `0xc104000`); the NGD
  `disable_stream` power fix is already in mainline (099460e42aa8). No extra q6afe DAI entries
  are needed. **dts**
- [x] CS47L35 codec on spi_7 (IRQ GPIO 46, reset GPIO 68, MCLK2 32 kHz; the binding also
  requires SPKVDD, DBVDD2, CPVDD2 and the GPIO/IRQ controller properties); check the DCVDD
  voltage before powering it. **dts**
  **Done** (river9; MCLK2 from PM8953 GPIO6 dtest3 in river25 made the mics work, 2026-12-12, [log](logs/2026-12-12-river25-mics.txt)).
- [x] CS35L41 speaker amp on i2c_2 at 0x40 (reset GPIO 94, IRQ GPIO 63, boost values copied
  exactly from Motorola's tree); first sound with the DSP bypassed, low volume. **dts**
  **Done** (river23 first sound; river26 self-test: clean to full scale at the caps, 2026-12-12, [log](logs/2026-12-12-river26-spk-selftest.txt)).
- [x] Madera SLIMbus data path: new glue between the codec and the Qualcomm SLIMbus stack
  (Motorola's `madera-slimbus.c` is a functional reference only); ask Cirrus first whether
  code exists. **new**
  **Done** (local glue, river9; bit-exact loopback).
- [x] Machine driver: SLIMbus back ends, Madera clocks, the codec-to-amp link, model
  `motorola-river`. **dts+drv**
  **Done** (river-madera.c, test-only; caps for HPOUT1, inputs, speaker).
- [ ] UCM2 profile: speaker, earpiece (start quiet), headphones, mics. **config** Installed 2026-12-12 with headphones, three mics and speaker (`fixes/ucm-drafts/mics-spk`); earpiece added the same day (`fixes/ucm-drafts/mics-spk-ep`, [sheet](approvals/river29-quickwins.md)). Earpiece clear at the ear in both rounds on 2026-12-18 ([log](logs/2026-12-18-unplugged-and-handson.txt)); the open audio items are below. Speaker first in the profile: drafted, not installed; the silent amplifier's battery cost has to be measured first.
- [x] Voice calls: q6voice SLIMbus ports. **dts+drv** Sound in both directions on riverX18, 2026-12-26 ([record](approvals/riverX18-outdoor.md)).
- [ ] Headset jack detection and buttons: port Madera accessory detection. **port**
  Plug in and out only: test kernel riverX09 ran from RAM 2026-12-19 and sees the plug
  ([outcome](approvals/riverX09.md#outcome)). Plug cycles by hand passed on riverX14 2026-12-24, also with nothing playing ([record](approvals/riverX14.md#outcome)). Microphone and buttons stay open.
- [ ] Louder speaker, the proper way: Motorola's protection firmware inside the amplifier first, more gain only after it is shown to protect
  ([research and steps](../../docs/research/river-loudspeaker-protection.md), 2026-12-26). **The firmware runs on the phone**, in silence, on test kernel riverX17 from RAM ([record](approvals/riverX17.md#outcome)). Sound through it passed on riverX18, limit unchanged at 8.5 dB: clean, no rattle, as good as without it or better ([record](approvals/riverX18-sound.md#outcome)). Next: show that it protects, before any more gain.
  riverX11 ([record](approvals/riverX11.md)), more gain without that firmware, is put aside.
- [x] **Automatic charging on riverX18**, 2026-12-26 ([record](approvals/riverX18-charging.md#outcome)).
- [x] riverX18 ends a charge by itself: 4190 mV, 4.084 V at rest, 2026-12-26.
- [x] The false charging fault after an interrupted charge (the guard kept the first starting temperature): mended in the [92 % kit](approvals/riverX18-92.md#outcome-2026-12-28), installed 2026-12-28.
- [x] A warning before the low-battery switch-off: [silent notices](fixes/README.md#low-battery-guard-2026-12-24), installed 2026-12-28 and shown on the phone. Open: seen in ordinary use.
- [ ] The percentage was far too high under heavy use: about 43 % shown shortly before the switch-off, 8 % after the start, 22 % at rest later (2026-12-28). River divides by 3047 mAh; the battery holds clearly less
  ([gauge notes](../../docs/research/river-gauge-scale.md), [order of work](../../docs/research/river-corrections-2026-12-28.md#8-the-percentage)). The first whole charge to 92 % gave 26.5 mAh per point, against 23 in the discharge and 30 for a new battery: one discharge between two long rests is still needed.
- [ ] SuperTuxKart hangs the graphics chip (17 times in half an hour, 2026-12-28; the kernel recovers it). In a run by itself the hang is a false alarm: 0 in 5 runs with a longer waiting time, 1 in each at the usual one ([results](../../docs/research/river-graphics-2026-12-28.md#results-on-river-2026-12-28)). Next: that setting from the start, then a real game.
- [x] Turning the screen after such a hang crashed phoc 0.59.0 and with it the session. Cause found: a missing check when an app's picture is gone ([part 7](../../docs/research/river-corrections-2026-12-28.md#7-graphics-chip-and-the-crash-of-phosh)).
  Repeated on the PC with phoc's own test program; with the check it keeps running and all 77 tests pass. Turned 16 times on River with the check in, no crash; [installed](fixes/README.md#mended-phoc-2026-12-28) 2026-12-28.
- [ ] Most GTK 4 apps lag. The graphics chip in place of the processor helps some and slows others down, so there is no switch for all ([measurements](../../docs/research/river-corrections-2026-12-28.md)). Next: the changed graphics drivers, one app at a time.
- [ ] The screen went black with Firefox and the keyboard, not the lock screen (2026-12-28). Nothing in the log; to be looked for by turning the screen by command.
- [ ] With the cable in, River starts again 15 to 30 s after it is switched off. Wanted, or should it stay off?
- [ ] A quick swap of the USB port during a charge (cable back within about a second) is taken for a fault, "the chip does not charge, state 7", seen on 2026-12-26 with charging safely off. The driver had not noticed the swap either, so its state does not help; the kernel's count of plug interrupts does. A draft exists, not installed.
- [x] Charging above that: [to about 92 %](approvals/riverX18-92.md#outcome-2026-12-28), installed 2026-12-28. 95 and 100 % later, each with its own approval.
- [ ] The main back camera sometimes does not answer at a start (timeout on its control bus), and then no camera is listed: once in 24 starts of riverX12, once in riverX18's first starts. A restart helps.
  Look for a second try in the driver or the bus.
- [ ] Recordings are too quiet (speech at arm's length about -48 dBFS). +12 dB tried 2026-12-26: -37 dBFS, better but still too quiet, nothing clipped ([record](approvals/riverX18-sound.md#outcome)); 15 to 20 dB more needed, in software. Then `IN1L Volume` 18, calls checked
  on their own ([values](../../docs/research/river-loudspeaker-protection.md#without-a-new-kernel)).
- [ ] Tests without SIM: done: speaker, earpiece (river27, -12 dB cap), headphones,
  bottom/top/back mics. Open: headset mic, 10 min without xruns, suspend/resume with the amp
  loaded, ADSP restart.

#### Haptics

- [x] Taps on the phone's keyboard are felt since 2026-12-26, with [a theme of our own](fixes/README.md#local-settings-and-test-files-2026-12-10).
- [x] Stronger start for short vibrations: felt and wanted for every day (2026-12-24, [riverX14](approvals/riverX14.md#outcome)); in the daily kernel riverX15. Test kernel riverX10, measured 2026-12-19
  ([record](approvals/riverX10.md#outcome)): about 8 dB more at the start of a tap. Long vibrations
  already use stock's level. Next: a 1 min feel check.
- [x] All vibrations come out at 75 to 78 % of what is asked (seen on riverX10). Very likely source, found
  2026-12-20: feedbackd, Phosh's vibration service, sets the motor's gain to a fixed 75 % when it opens the
  device (`src/fbd-dev-vibra.c`, read in its main branch; 0.8.10 is installed). There is no setting for it:
  `max-haptic-strength` is already 1.0. The stronger start of riverX10 stays the way to more strength.
- [x] **Chip identified 2026-12-10: Awinic AW8691 at i2c_2 0x5B, ID `0x91`**, once PMI632 GPIO 8
  (its reset) is driven high ([log](logs/2026-12-10-river4-haptics-id.txt)). Earlier plan: identify the chip first: a test dtb enabling i2c_2 with no drivers bound, then single reads
  of register 0x00 at 0x5B (expect 0x91, AW8691) and 0x5A; no full bus scan (the amp, SAR sensor
  and a boost converter share the bus). **dts**
  Test dtb built 2026-12-10 (`fixes/dt/river-i2c2.dts`, not installed). Motorola's common overlay
  lists a TI DRV2624 at 0x5A, so both chips are possible on river units.
  Research 2026-12-10 ([audio/haptics research](../../docs/research/river-audio-haptics-2026-12-10.md)): production river has the Awinic AW869x at 0x5B (the DRV2624
  node is only for EVT0 boards); its reset is PMI632 GPIO 8, which mainline never configures,
  and downstream accepts only ID 0x91 (AW8691). No mainline
  driver covers the AW8691 (the pending AW8695 v4 accepts only 0x95).
  2026-12-10, test kernel river3 with `i2c_2` enabled: neither 0x5A nor 0x5B answers a single
  read ([log](logs/2026-12-10-river3-sleep-current.txt)).
  Since 2026-12-10 no install is needed: enable `i2c_2` in the test kernel's dts and boot it
  from RAM without keys ([custom-kernel.md](../../docs/guides/custom-kernel.md), section 5).
- [ ] AW8691 at i2c_2 0x5B (reset PMI632 GPIO 8, IRQ PM8953 GPIO 5): the pending AW8695 driver
  (v4) plus an AW8691 variant (ID 0x91; v4 has no F0 detection any more, so no F0 tweak is
  needed); i2c_2 enablement. **port** Being ported 2026-12-10 (branch `river-haptics`, feature
  roadmap Track E). **Works locally** (river27 buzz test; driver in the daily kernel river29 since 2026-12-12); the stronger start (riverX10, above) and the upstream variant still open.
- [ ] Leave `pmi632_vib` disabled (Motorola deletes it on river).
- [ ] Tests: buzz test done and felt by hand (river27, 2026-12-12). Open: an `fftest` run (no
  hands needed) and Phosh keyboard feedback felt by hand: the udev rule that gives feedbackd
  the device is installed since 2026-12-12 ([sheet](approvals/river29-quickwins.md)).
- [ ] Upstream: report the AW8691 behaviour on the AW8695 series (kernel; disclosure).

#### Torch and camera flash

- [x] Konrad Dybcio's PMI632 flash series (2026-12-02) in the test kernel,
  `CONFIG_LEDS_QCOM_FLASH=m`, river node (channel 1, flash 625 mA, torch 100 mA, timeout
  1.28 s, from Motorola's river overlay). **dts+drv** 2026-12-10: the torch lights at 100 mA
  (registers confirm the current), no fault, and Phosh's torch button works ([log](logs/2026-12-10-river1-testkernel.txt)).
- [ ] Tests left: flash synced with a camera capture. The timed strobe passed on river29
  ([log](logs/2026-12-12-river29-strobe.txt)); torch on/off and the Phosh toggle pass; the
  smallest step (5 mA) is too dim to see.
- [ ] Upstream: `Tested-by` from river (PMI632 on SDM632 is a second SoC for it).

#### Power and wake

- [x] Suspend baseline, 2026-12-10: 146 s in s2idle unplugged, woken by the Power key; touch
  and Wi-Fi work afterwards ([log](logs/2026-12-10-hx83112a-luca-v1.txt)). With USB plugged the
  phone wakes again within a second on Nura's kernel; on test kernel river3 plugging USB did not
  wake it ([log](logs/2026-12-10-river3-sleep-current.txt)). Cause open.
- [x] **Sleep current measured, 2026-12-10: about 30.6 mA in s2idle** (about 1 %/h, four days of
  standby), from the fuel gauge's own samples taken during a 7.5-minute sleep ([log](logs/2026-12-10-river3-sleep-current.txt)). Not a
  deep sleep (a collapsed SoC would be a few mA).
- [x] Standby of river29 as carried, 2026-12-19 ([record](approvals/river29-long-unplugged-run.md)):
  30.4 mA asleep by the gauge, steady over 50 sleeps; about 1.7 %/h by rest voltage.
- [ ] Gauge scale and cell capacity: the rest voltage asks for about 1.44 times the gauge's charge.
  Compare the gauge with a known load, or discharge further with two hours of rest on both sides.
- [ ] The touch-gauge kernel booked 84 mA asleep in one run and 51 mA in the next (2026-12-18);
  river29 was in neither state. Cause unknown.
- [x] Superseded estimate, 2026-12-10: 55 min of s2idle cost about 54 mV under load, at most
  about 7 %/h (around 200 mA; upper bound, [log](logs/2026-12-10-charging-and-sleep.txt)). s2idle is not a deep sleep here: see the RPM
  statistics item in Track 5.
- [ ] Waking needed two Power presses (seen on Nura's kernel): the first woke the phone, the
  screen blinked and went dark again (the press is also handled as a normal key press). With it, the BOE panel driver
  logs `SET_DISPLAY_OFF failed: -110` when suspending with the screen off and again after
  resume. Research done 2026-12-10
  ([open questions](../../docs/research/river-open-questions-2026-12-10.md)): probably a race in
  Phosh, which blanks the screen on key release (Phosh issue 941; not confirmed on the phone);
  the -110 is a known msm DSI video-mode problem. Next: capture one resume with
  `G_MESSAGES_DEBUG=phosh-screen-saver-manager`. 2026-12-18: not reproduced on river29 (one
  press woke the phone in 3 of 3 rounds, [log](logs/2026-12-18-unplugged-and-handson.txt)); kept
  open until it stays away in daily use.
- [ ] Wake on incoming call or SMS from s2idle: not supported in the kernel today (SMD/QRTR
  interrupts are not wake-enabled). Test once the SIM is back in the phone (out since the Android trip). **dts+drv**

#### Tests with the gear on hand (no new kernel)

- [x] GPU frequency scaling: `/sys/class/devfreq/1c00000.gpu` (read-only). `simple_ondemand`,
  idles at 19.2 MHz, nine steps to 725 MHz; `trans_stat` shows it scaling, with most busy time
  at 725 MHz ([log](logs/2026-12-10-platform-readonly.txt)).
- [x] (done 2026-12-18 through a USB-C hub, [OTG](approvals/river29-otg-host.md), [desk checks](approvals/river29-desk2.md)) USB OTG from SSH over Wi-Fi: flash drive, keyboard, unplug returns to device mode,
  both plug sides (done 2026-12-18); note the 1 A VBUS limit. 2026-12-18: works through a bus-powered hub
  (host, 5 V out, drive read, back to device mode, both plug sides). Sitting 6 (2026-12-18,
  [record](approvals/river29-desk2.md)): a USB keyboard and a USB mouse work through the hub
  (done); the hub drew up to about 920 mA with Ethernet, keyboard and mouse, near the 1 A limit.
  Ethernet works (retry 2026-12-18). Still open: power delivery into the hub while the phone is host (needs a
  power-role negotiation, research first; Alexander wants both).
- [x] Ethernet through the hub: Sitting 6 (2026-12-18) bound `r8152` (RTL8153B), link 1000
  full, DHCP address and gateway, but the download bound to the wired port failed after 3.3 s
  with "host unreachable".
  Its "0 of 5 gateway pings" is void: the round pinged `0.0.0.1` (the gateway pattern also
  matched `requested_routers = 1`; fixed, and the retry also saves the wired neighbour table).
  **Retry the same day passed**: gateway ping 5/5, 4 MB in 0.42 s through the wired port; the
  "Hub Ethernet" profile is kept (autoconnect when the hub with a cable is plugged in).
- [ ] microSD: hot insert and remove (done 2026-12-18, Sitting 6: the card left and came back as
  SDR104, the same data read after), exFAT/FAT32, survives suspend. Read speed done
  2026-12-10: UHS SDR104 (200 MHz, 4-bit), 74 MB/s (`dd`, 512 MB, direct).
- [x] Volume keys in Phosh: work on river29 (2026-12-18, Sitting 6: three presses each way,
  the volume steps up and back down).
- [x] Bluetooth: pair a device, then test audio over Bluetooth: works on river29 (2026-12-18, headphones, three tones heard).
- [x] Bluetooth keyboard, paired and kept (2026-12-18, Sitting 6): typing and its touchpad work
  (a tap and a click both arrive as `BTN_LEFT`); it reconnects by itself in 13 s after an
  off/on. Its input device came only after an off/on following the pairing, and it dropped
  once for about 4 s.
- [ ] **Headset mic and button paused.** Alexander plans to test the same headset on Android next week. [Evidence and comparison checklist](../../docs/research/river-headset.md).

#### SIM-dependent (later; no SIM in the phone since 2026-12-11)

- [x] GPS readiness, read-only (2026-12-10, [log](logs/2026-12-10-gps-readiness.txt)): ModemManager
  1.25.95 offers gps-raw/nmea and both A-GPS modes with XTRA; memshare loaded; geoclue has the
  modem source. Without a SIM the modem stays `failed: sim-missing`, so the outdoor test needs the SIM.
- [ ] GPS outdoors (memshare, which the modem's GPS needs, is already loaded):
  `mmcli -m any --location-enable-gps-nmea`, time to first fix; engine lock
  (`qmicli -d qrtr://0 --loc-set-engine-lock=none`) and XTRA injection if needed; geoclue and
  GNOME Maps. Works on 2026-12-26, but not under open sky ([record](approvals/riverX18-outdoor.md)); one run under open sky is left, no SIM needed.
- [x] Incoming call while awake, SMS from another number: 2026-12-26.
- [ ] Incoming call and SMS while suspended.

### Track 2: touch upstream (decided: all three, in order)

- [ ] **Tested-by on Luca Weiss's HX83112A series** (patchwork series 1149516): build his exact
  binding and driver patches for 7.1.3 (the driver's ID-table hunk needs a hand backport), a
  dtb without supply properties and without `l10` always-on, then the checklist in
  [kernel.md](../../docs/upstream/kernel.md): probe, 45 s position test, 10 screen off/on
  cycles, suspend/resume, 5 cold boots, `rmmod`/`insmod`, probe with the screen off. Alexander
  writes and sends the reply himself.
  - [x] Module and dtb built and installed (2026-12-10); clean probe, IRQ named `hx83112a`
    ([log](logs/2026-12-10-hx83112a-luca-v1.txt)).
  - [x] Position test (full screen, 52 touches) and screen off/on cycles (79 touches over 9
    recorded cycles) pass, 2026-12-10.
  - [x] Suspend/resume (146 s s2idle), 5 of 5 cold boots and module reload pass, 2026-12-10.
  - [x] Probe with the screen off: **fails silently and is never retried**; touch stays dead
    until the module is reloaded with the screen on. Worth reporting with the Tested-by.
  - [x] Local fix tested 2026-12-10 (test kernel river7, [log](logs/2026-12-10-river7-touch-follower.txt)): with the driver as a panel
    follower that starts the chip at the first panel enable, a load with the screen off binds,
    waits, and touch works as soon as the screen comes on. Boot, reload and off/on cycles pass;
    suspend and cold boot not run yet. Branch `river-touch2`; local, not for submission (the
    binding has no `panel` property).
  - [x] Also works built into the tree (test kernel), given `touchscreen-size-x/y` in the node.
  - [x] Two fingers: pinch gestures work in Firefox (seen by Alexander, 2026-12-10).
  - [x] Installed version chosen 2026-12-10: Luca's. Artifacts and sources renamed so that
    `river-apply-fixes.sh --check` reports all four fixes present; the local variant is kept as
    `…-local…ko` and `…-l10on.dtb` ([fixes/README.md](fixes/README.md), fix 4).
  - [ ] The reply itself (Alexander).
  - [x] `l10` without always-on: touch still works minutes after boot with `l10` at 0 users.
- [ ] **msm8953-mainline:** the river dts touch node (`himax,hx83112a` at 0x48, disabled for
  lk2nd to enable) and the Novatek node disabled. Ask barni2000 which base branch first.
  Written by Alexander ([msm8953-mainline.md](../../docs/upstream/msm8953-mainline.md)).
- [ ] **lk2nd:** map the BOE panel to `himax,hx83112a` (`dts: msm8953: motorola-river: ...`);
  disclosed assistance is accepted there ([lk2nd.md](../../docs/upstream/lk2nd.md)).
- [ ] Later, with Val Packett: the river board dts in mainline Linux.

### Track 3: IMU (the original goal)

- [x] ~~Read-only pinmux check of the SSC buses~~ Dropped 2026-12-10 (pinctrl dumps are forbidden and would not show ownership); replaced by a pin-claim test kernel ([feature roadmap](../../docs/feature-roadmap.md), Track D2).
- [x] Magnetometer MMC5603 (SSC i2c bus 4, 0x30) over i2c-gpio on GPIO 14/15, as sibling phones
  do. **dts** **Reads on Linux 2026-12-12** (river27, [log](logs/2026-12-12-river27.txt)); In the daily kernel river29; calibration in userspace still to do.
- [x] Proximity near level: 500 from riverX14 on, installed with riverX15 on 2026-12-24 ([rule](fixes/proximity/61-river-proximity.rules)).
- [ ] Light/proximity TMD3702 (0x49, IRQ GPIO 43): no mainline compatible yet. **new** Local polled driver (river28, 2026-12-12, [log](logs/2026-12-12-river28-light.txt)): chip answers, **proximity and light work** (1280 counts with the room light, 0 dark; [log](logs/2026-12-12-river-therm-and-light.txt)). In the daily kernel river29 since 2026-12-12; Proximity in iio-sensor-proxy since 2026-12-12: the near-level rule is installed and HasProximity reads true ([sheet](approvals/river29-quickwins.md)); the level 150 is provisional. Lux conversion and the final near level still to do. **2026-12-18: proximity does not respond** (97-107 counts covered, uncovered and with a hand at 3 cm; light dropped to 0 when covered): log STATUS/PDATA per read, read back the pulse and LED settings, check the stock device tree for an IR-LED supply before setting any level.
  **Cause found 2026-12-19** with test kernel riverX08 ([outcome](approvals/riverX08.md#outcome)): the
  infrared emitter lacks its `pm8953_l10` supply; with it on, 103 becomes 780 face down. Next: cover
  and hover rounds by hand, the near level, then the supply in the daily kernel.
- [x] LSM6DSM accel/gyro (SSC SPI, IRQ GPIO 42) over spi-gpio; the GPIO 20-23 mapping is an
  inference to verify. **dts**
  **Done** (river18: bit-banged SPI, mount matrix measured; in the daily kernel river29, and in
  river26 before it).
- [x] Mount matrix and validation against the Android log (axes, 9.8 m/s² at rest, rate).
  **Done 2026-12-12** ([log](logs/2026-12-12-imu-vs-android.txt)): river26's matrix is right; Motorola's sensor registry gives the same axes; flat |g| 9.87 m/s² on both. Android never logged the accelerometer during the poses, so no per-pose numbers.
- [x] ~~Fallback: SMGR route~~ Not needed: the SSC buses work from Linux (river15 pin claim,
  river18 IMU).
- [x] Screen rotation in Phosh works, 2026-12-24 ([riverX14](approvals/riverX14.md#outcome)): unlocked and with the rotation lock off, the screen follows every quarter turn. Before: on 2026-12-18 the accelerometer and iio-sensor-proxy followed
  quarter turns (right-up, left-up) with rotation lock off, but the screen transform stayed 0.
  Look at Phosh's accelerometer claim and the lock-screen state, then one check by hand
  (unlocked, rotation lock off in quick settings).
  Likely cause, from the phosh v0.59.0 source (2026-12-18), not yet proven on the phone: Phosh
  ignores the sensor while its lock screen is up, even a swipe-only one. Diagnosis 2026-12-19,
  read only: after autologin the lock screen is up from the session start, and the rotation lock
  is on as well (a stored setting, origin unknown); sensor and claim permission are fine. The
  installed Phosh binary holds the same rule. Next: rotation lock off, turn the phone, and swipe
  the lock screen away while it is turned; the screen should turn at that moment.
- [ ] Compass heading test away from the lab: the lab desk has iron and magnets (quarter turns
  moved the reading by only about 3 uT on 2026-12-18). The offset is not fixed: it moved to
  about 62-66 uT total after a magnet exposure. Repeat 6a and 6b elsewhere, near the end of the list.
- [ ] Upstream: dts via msm8953-mainline (Alexander), mainline later
  ([roadmap Phase 2](../../docs/roadmap.md)).

### Track 4: cameras

- [x] Enable CAMSS and CCI in the river dts (Val's commit `4f8f847cb5c6` on PR #239). **dts**
  **Done** (river12).
- [x] Front S5K4H7 and wide S5K5E9: drivers only on PR #239's branch; build and test. **port**
  **Done** (river13/16/20; in the daily kernel river29).
- [x] Main OV12A10: driver now on the list (tissot series v5, 720p mode only so far; 12 MP needs
  new mode tables from its author); river's address is most likely 0x36 (from Motorola's
  camera library), so no clash with the front camera; DT rotation 270. **dts+drv**
  **Done** at 720p (river17c; in the daily kernel river29). 12 MP modes still need the author.
- [ ] Autofocus VCM (LC898217XH) and module EEPROM (GT24P64B). **dts+drv**
- [ ] libcamera: `cam -l`, captures, gnome-snapshot. **config** `cam` lists and captures all three (river21b, river26 night test 2026-12-12: real scenes after 60 frames). Snapshot is installed and not tried yet; check and one alternative: [guide](../../docs/guides/river-camera-app.md). (libcamera refuses AI-assisted
  contributions; any sensor-helper patch is Alexander's own work.)
- [ ] Upstream: `Tested-by` on the tissot CAMSS/OV12A10 patches and on sensor drivers when posted.

### Shutdown hang

- [ ] **About 2 in 100 restarts into Motorola's fastboot hang during the shutdown**, found 2026-12-19
  with [riverX07](approvals/riverX07.md#outcome). The phone is back on the installed kernel by
  itself after 36-38 s without USB. Seen four times in about 130 such restarts, in the PC's USB log:
  2026-12-11, 2026-12-12 (river-therm), 2026-12-13 (installed river29) and 2026-12-19 (riverX07).
  Plain reboots: none seen in about 89, which does not clear them.
  Known: the last log line is 0.23 s after the request and the USB link drops at about 1.1 s; the
  file systems were not unmounted (journal recovery at the next boot); no crash record in pstore,
  which does survive a normal restart. Too fast for a kernel panic (120 s timeout) and no Linux
  watchdog is built in, so something outside Linux ends the hang, probably firmware.
  **Tried on purpose, 2026-12-19: 0 hangs in 81 restarts** (riverX07 40, river29 41, alternating, 69
  minutes, with a recorder running to the end of each shutdown), after 0 in 5 in a trial. riverX07 is
  no worse than river29 here. This does not clear the fault: at 3 in 100, a run of 81 stays clean
  about 1 time in 12. All but the first were asked about 29 s after boot; the earlier four came in other
  states, so time since boot or what ran before may matter.
  **Seen a fifth time, 2026-12-19**, in the first endurance run of riverX07: the seventh restart, 44
  minutes after boot and after four sleeps. USB went away about as usual and river29 was back after 38 s. No recorder ran,
  but the pmsg record in ramoops survived the hang, so a recorder can show the step. The endurance run was
  repeated with the recorder at every restart: **16 of 16 clean** in 10 hours, 15 of them from riverX07 after
  30 to 44 minutes of use. So neither long uptime nor sleeps alone cause it. The recorder may also hide
  it.
  **Seen a sixth time, 2026-12-20**, in an endurance run of riverX12: the third restart, after four sleeps, 10 s after the
  last wake, river29 back by itself after about 38 s. No recorder ran. Restarts from riverX07 or riverX12 after such use: 2 hangs
  in 8 without the recorder, 0 in 16 with it. That hints that the recorder hides the fault, but chance alone gives
  this about 1 time in 9. The last sleep's length and the screen-off error do not separate hangs from
  clean restarts. Total now: six hangs in about 245 restarts.
  Not known: which step hangs. Suspects: stopping the modem or Wi-Fi processor, the USB gadget
  switch, the display handover. Next: no more restart rounds for their own sake; compare what ran
  before the known hangs, and leave the recorder on in restarts that other tests need anyway.
  Until then: never restart the phone while the charging module is loaded.

### Found in the riverX07 endurance run

- [ ] **Screen-off command fails now and then** (`sending DCS SET_DISPLAY_OFF failed: -110`). Old, also on
  river29: 9 of 40 shutdowns on each kernel. On riverX07 it hit 7 of 8 suspends and 2 of 40 plain
  screen-offs with full logs. The command goes out after the video stopped but before the display host is
  reset; why it only fails sometimes is inferred, not proven. No harm seen: the screen was reported on and touch
  bound after every cycle; flash, wear and sleep current were not checked. No fix needed before the
  install. In the second run it appeared in each of the 16 boots, first at a screen-off in 8 and at a sleep in
  8; all screen and touch checks still passed. Later: send screen-off and sleep-in from the panel's `disable` step, in its own test kernel.
- [ ] **Sleeps without gauge readings**: 16 of 28 timed sleeps on USB. Very likely an effect of the cable: at about
  0 mA the gauge rests and takes a new resting voltage instead, which corrects the percentage. It stayed
  within one point of the voltage table. Second run: 37 of 64, and it depends on the length: 16 of 22 at 120 s,
  21 of 21 at 540 s, 0 of 21 at 900 s. **Explained 2026-12-20:** at every one of these wakes the
  gauge was at rest (both sample counters zero, a new resting voltage taken), after 900 s too. The driver counts a
  window longer than its memory as fully sampled, by length alone, so the 900 s sleeps only looked measured. No
  effect on the percentage so far: the new resting voltage resets the count at the same moment. One-line fix in
  test kernel [riverX12](approvals/riverX12.md), which passed the full acceptance run the same day. On battery the older gauge images booked 14 of 14 sleeps;
  riverX07 has not slept on battery yet. Next, **before the install**: one short unplugged run of riverX07 with
  sleeps of 120, 540, 900 and 540 s, saving the gauge's `follow` file around each.

### Track 5: platform polish

- [ ] Boot warning `pclk0_clk_src: rcg didn't update its configuration`: harmless;
  `CLK_OPS_PARENT_ENABLE` in `gcc-msm8953.c` fixed it on sdm660 (SoC-wide change). **dts+drv**
  Seen on this unit since 2026-12-10, twice at 1.57 s while the panel driver loads, on test kernels
  that load it from the initramfs ([log](logs/2026-12-10-river5-spi7-bus.txt)); harmless so far.
- [x] Board thermistors (msm, charger, quiet) as thermal zones. **dts** **Done 2026-12-12** (river-therm: msm, chg, pa, xo, quiet read 26-29 C, [log](logs/2026-12-12-river-therm-and-light.txt)); in the daily kernel river29 since 2026-12-12. On Nura's own kernel
  (2026-12-10) only CPU, GPU, PMI632 and PM8953 zones exist ([log](logs/2026-12-10-platform-readonly.txt)); river29 adds msm, chg,
  pa, xo and quiet (PM8953 VADC MPP2/MPP4, PMI632 ADC5).
- [x] RPM sleep statistics work, 2026-12-10 (test kernel river3,
  [log](logs/2026-12-10-river3-sleep-current.txt)): `qcom,rpm-stats` at `0x290000`, size
  `0x10000`, shows `vlow` and `vmin`, both at count 0 after two sleeps. The node is right for
  msm8953; the dts line for msm8953-mainline is Alexander's to write. **dts**
  Candidate dtb: `fixes/dt/river-i2c2-rpmstats.dts`. Measured sleep current: 30.6 mA ([log](logs/2026-12-10-river3-sleep-current.txt)); the earlier 7 %/h estimate is superseded.
- [x] Notification LED: check visually whether one exists (charging, phone off) before any dts.
  `CONFIG_LEDS_QCOM_LPG=m`; no LED node in the dtb, only the MMC activity LEDs exist ([log](logs/2026-12-10-platform-readonly.txt)).
  **Closed 2026-12-12:** under stock Android Alexander saw no LED (harvest step k02, "no led").
- [ ] SAR sensor SX9331 (i2c_2 0x28): new driver, low value; only RF power back-off. **new**

### Track 6: community and documentation

- [ ] Nura v26.12 test report for river in pmaports issue 5102, written by Alexander. The testing
  period ended 2026-12-13 and no report is recorded here
  ([wiki-and-testing.md](../../docs/upstream/wiki-and-testing.md)); register on
  gitlab.nura.eco first (approval takes about a day).
- [ ] Nura: the Wi-Fi NV file, rmtfs A/B slot and tqftpserv findings as issues or MRs, written
  by Alexander ([pmaports.md](../../docs/upstream/pmaports.md),
  [rmtfs-tqftpserv.md](../../docs/upstream/rmtfs-tqftpserv.md)).
- [ ] Wiki river page status, agreed with ValPackett (BOE touch variant, fixes needed on v26.12).
- [ ] Keep this worklist, `device.md` and `docs/roadmap.md` current after each session.

### Closed: not feasible or no hardware

- [x] Fingerprint: Egistec ET516 on TrustZone-owned SPI; matching in a closed TZ app. **n/a** A research milestone, last in the [feature roadmap](../../docs/feature-roadmap.md), investigates the TrustZone route (desk research only, no hardware access).
- [x] NFC: only on XT1962-5; this is XT1962-4. **n/a**
- [x] IR: none on river. **n/a**
- [x] Plasma Mobile on Nura: **dropped 2026-12-17**, Phosh stays. Reached: simulated package transaction, staged package root, nested smoke test under Phosh with software rendering; no native session.
- [x] Mobian: **paused 2026-12-17**. Reached: a Debian trixie arm64 root on the TF card boots natively under the touch-gauge test kernel and returns to river29; firmware subset staged. No login, no Mobian interface ([timeline](device.md#timeline)).
- [x] FM radio: **works under Linux** (2026-12-12): the WCNSS firmware offers `APPS_FM`; the receiver is driven from userspace ([notes](../../docs/research/river-fm-2026-12-12.md)), its audio comes through the new INT_FM_TX DSP port (test kernel river31), and `scripts/river-radio.py` plays it live to the earphones or the loudspeaker with tune, seek and status ([guide](../../docs/guides/fm-radio.md); logs: [outdoors](logs/2026-12-12-river31-fm-live.txt), [tool](logs/2026-12-12-river31-radio-tool.txt)). Earphones are the antenna; reception is best outdoors. Open: the INT_FM_TX port in the daily kernel (in the candidate riverX07; install with a yes). A Phosh app is being adapted since 2026-12-24 ([everyday apps](../../docs/guides/phone-apps.md)).
- [ ] **FM radio app on Phosh**: installed and playing on riverX12, but about 20 dB too weak ([trial](approvals/river-apps.md#fm-radio-trial)). The lab tool is as weak, so not the app. Measured indoors: judge it outdoors with a headset as antenna, then decide whether anything is wrong.
- [x] **Video playback on Phosh** ([fix and measurements](../../docs/guides/phone-apps.md#video-playback)): both players show 1080p at 30 frames per second. Open: hardware decoding for VP8 and VP9, which would save power.
- [x] WhatsApp calls in both directions on the loudspeaker, incoming calls ring ([record](approvals/river-apps.md#whatsapp-calls-and-a-4-pole-headset-2026-12-27)).
- [ ] WhatsApp on a phone's screen: [the add-on](approvals/river-apps.md#whatsapp-on-a-phones-screen-2026-12-27) is installed and works on the real page; a call with it passed on 2026-12-30. Next: a video, because of the freeze with WebGL.
- [ ] **WhatsApp video calls:** the other side's camera shows on River since 2026-12-31, seen in a call; the hardware video decoder was the cause of the black picture ([record](approvals/river-apps.md#a-whatsapp-video-call-2026-12-31)). Left: the other side's shared screen without a load test beside it, and sharing River's own screen. The normal Firefox uses the same decoder; whether its videos suffer is not tested.
- [x] WhatsApp always reachable: [installed on 2026-12-30](approvals/river-apps.md#whatsapp-always-on-2026-12-30). Open: an answered call with it, without a question for the microphone; the battery cost of a whole day; sleep after it closed at a low battery.
- [ ] Camera app: photos in daylight with the back cameras free; why the main camera gives only 1024×576 in the app.
- [ ] **FM kernel radio driver**. [X02 results](logs/2026-12-12-riverX02-desk.txt) showed poll, timeout, suspend and power cycling issues. [X03](logs/2026-12-13-riverX03-desk.txt) passed compliance and both injected RDS formats. Single-loss recovery, delayed replies, concurrent handles and active suspend refusal passed. Confirmed loudspeaker reception on 97.7 MHz. The [X04 run](logs/2026-12-13-riverX04-suspend.txt) passed both idle sleep checks without the Madera warning. The listener confirmed 97.7 MHz after wake. The [X04 disconnect check](logs/2026-12-13-riverX04-unbind.txt) freed the reader but re-enable timed out. The [X05 rebind retest](logs/2026-12-13-riverX05-unbind.txt) passed reader disconnect, tuning on a new handle and 48/48 compliance. The [WCNSS restart](logs/2026-12-13-riverX05-wcnss.txt) stalled in Wi-Fi removal. The [X06 restart](logs/2026-12-13-riverX06-wcnss.txt) passed with Wi-Fi down. The [X06 RDS decoder](logs/2026-12-13-riverX06-rds.txt) matched firmware payloads on two stations. Raw block integrity bits and active Wi-Fi teardown recovery remain open. Client retest open: 60 s of 97.7 MHz (the best station here; skip 95.9) with text updates, no new FIFO overruns (593 [before the fix](logs/2026-12-14-riverX06-rds-text.txt)), no transport drops and a clean close (ask Alexander before playing it on the speaker); on 2026-12-17 no groups arrived at -98 dBm, inconclusive.
- [ ] **AM radio through a USB SDR stick** (Alexander, 2026-12-12: his favourite AM station plays cumbias): the phone's FM chip has no AM band, so an RTL-SDR-type stick on USB-C OTG with a medium-wave antenna (long wire or loop), received with `rtl_fm` (AM mode) or an SDR app and played through PulseAudio. USB OTG works since 2026-12-18 (1 A limit); mind the stick's power draw while Linux cannot charge. Fallback: the station's internet stream. **config**
