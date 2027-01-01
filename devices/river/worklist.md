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
- [ ] **Recovery from a bad device tree:** a missing one passed on 2026-12-20 ([drill](approvals/river-bad-boot-drill.md#outcome)): lk2nd opens its own fastboot by itself, a kernel from RAM starts, the menu goes back over SSH, nothing is flashed.
  Open: a device tree that is there but wrong, so that the kernel hangs. Expected to need Volume Down at power-on.
- [x] **Second backup copy** of `backups/river/2026-12-10-fetch/` on another disk: its 58 sums checked there on 2026-12-31. The later partition and system backups up to 2026-12-30 are on that disk too.
- [ ] That second disk is not encrypted, and the backups hold the phone's identity ([guide](../../docs/guides/backups.md)).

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
- [ ] Left of test 4: charging stays off over a power-off. No hands needed: with the cable in River starts again by itself. That shows less than a power-off without a cable.
- [x] Short current dips while charging: harmless ([evaluation](../../docs/research/river-charge-controller-design.md#low-current-samples), 2026-12-31). 19 of 22 last half a second at most and go with short work of the phone; in the three long ones the chip reports that the phone needs more than the 500 mA of the port.
- [x] Charging step 3, what a reset leaves in charge enable ([record](approvals/river29-charge-reset.md#outcome-of-2026-12-23)), 2026-12-23: off after a crash and after a
  restart, one run each, cable pulled right after the reset.
- [x] Restart with the cable left in: passed on riverX13 and, in the middle of a charge, on riverX15, 2026-12-24.
- [x] Charging step 4, voltage, temperature and cable stops ([record](approvals/river29-charge-stops.md#outcome-of-2026-12-23)), 2026-12-23: the driver stopped the charge in
  each case, with lowered limits.
- [x] Charging step 5, first full charge, reached another way than in the [design](../../docs/research/river-charger-steps-4-5-design.md): the first whole charge ended by our own rule for the falling current at about 92 % on 2026-12-28 ([record](approvals/riverX18-92.md#outcome-2026-12-28)); the hardware dead-man was proven with the real driver on 2026-12-24 ([record](approvals/riverX13-controller-charge.md)). Not shown: the chip's own stop, and a kernel that freezes during a charge.
- [ ] One charge at the 4.37 V setting, about 95 % at rest: approved, rehearsal pending ([record](approvals/riverX18-100.md)).
- [x] Automatic charge control ([design](../../docs/research/river-charge-controller-design.md)): installed 2026-12-24, on riverX18 since 2026-12-26, with wall chargers since 2026-12-31 ([guide](../../docs/guides/charging.md)).
- [ ] Charging while the PC sleeps or is off ([rule](../../docs/research/river-charge-controller-design.md#a-pc-that-sleeps-or-is-off)): tested on the PC only, not installed, no approval record yet. A port that loses its power with the PC, like the laptop's, cannot do it. The desktop's port is still to be recorded.
- [x] Low-battery guard: [installed 2026-12-24](approvals/river-lowbatt.md#outcome), limit 3.75 V at rest. Open: a power-off straight from sleep, and going back to sleep on battery.
- [x] Root filesystem backup with `scripts/river-rootfs-backup.sh`
  ([guide](../../docs/guides/backups.md)): **done 2026-12-19**, 1.8 GB, 159,762 entries. A second copy is on another disk.
- [x] Bad-boot drill passed 2026-12-20 ([record](approvals/river-bad-boot-drill.md#outcome)); riverX12 was then
  installed instead of riverX07. lk2nd never tries a second boot entry by itself, so the way
  back is SSH or river29 from RAM.
- [ ] Upgrade drill: [guide](../../docs/guides/upgrading-river.md) and read-only check (`scripts/river-apply-fixes.sh --upgrade-check`) ready, kernel package held since 2026-12-24. The repair of the boot menu was needed for real on 2026-12-31, after `openocd` had reset it ([record](approvals/riverX20.md#outcome-of-the-start-on-2026-12-31)), and worked.
  Left: the check must know the menu as changed on 2026-12-30 (by its code it now says STOP on the good one); then one `apk upgrade` with the drill.
- [x] ~~Until a charger driver exists, charge in Motorola's fastboot~~: not needed from a PC since 2026-12-24, River charges by itself ([guide](../../docs/guides/river-fastboot-topup.md), still the way below 3.40 V at rest).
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
- [ ] Later: an installable package (pmbootstrap, local pmaports fork) to replace the hand-installed `/boot/riverX18` entry. A package that rewrites the boot menu drops hand-made entries, as `openocd` did on 2026-12-30 ([record](approvals/riverX20.md#outcome-of-the-start-on-2026-12-31)). Needs `pmbootstrap` installed. **config**
- [x] Fuel gauge works in the test kernel (2026-12-10, [log](logs/2026-12-10-river1-testkernel.txt)): Val Packett's QGauge series v1,
  river battery node (3000 mAh, 3.4-4.4 V) with the ATL OCV tables. Phosh and upower show
  79 %, 4.09 V, 27 °C; on battery the current reads -250 to -390 mA. **dts+drv**
  - [x] Limit of v1, the percentage stood still while the phone was awake: it follows the current since riverX12 (2026-12-20) and is pulled towards the voltage since 2026-12-30 ([how](fixes/README.md#battery-percentage-that-follows-the-voltage-2026-12-30)). One check, high up: 78 % shown, 79 % by the voltage.
  - [x] OCV tables converted, both variants (ATL and SCUD), checked with `dtc` (2026-12-10):
    `fixes/dt/river-battery-jg30-*-ocv.dtsi`.
  - [x] Which battery is fitted: **ATL** (Motorola fastboot `getvar battid` = SB18C34004,
    2026-12-10; no need to open the phone).
- [x] Battery temperature: the ADC5 `BAT_THERM_100K_PU` patch and `channel@4a` give 27-31 °C;
  the fuel-gauge node needs `io-channels`/`io-channel-names = "batt-therm"` (2026-12-10). **dts+drv**
- [x] Charger driver: SMB5 backports for `qcom_smbx` plus a PMI632 entry with the right float-voltage encoding (3.6 V + 10 mV per step; PR #239's entry is wrong, see above). **dts+drv** Installed since 2026-12-24 ([record](approvals/riverX18-92.md#outcome-2026-12-28)).
  Passed: the chip's own cutoff ([record](approvals/river29-watchdog-cutoff.md#runs-of-2026-12-23)); voltage, temperature and cable stops, the first two with lowered limits ([record](approvals/river29-charge-stops.md#outcome-of-2026-12-23)).
- [ ] **Faster charging from a PC, as a choice** (Alexander, 2026-12-31), for example `river-charging pc fast`: 900 mA from a USB 3 port in place of 500 mA, by estimate about 0.8 A into the battery in place of 0.3 A. River talks USB 2 and cannot see that the port is a USB 3 one, so the person says it; 300 mA stays the default.
  The driver limits a PC port to 500 mA and takes its steps at wall chargers only, so it needs a change too. Then the guard's settings, tests, and a first try at the desktop's USB 3 port, where River is. After [wall charging](approvals/riverX18-wall.md).
- [x] Charging from a wall charger under Linux, installed on 2026-12-31 ([record](approvals/riverX18-wall.md#outcome-2026-12-31), [research](../../docs/research/river-turbopower.md)): one charge at a Dell on 2026-12-31, up to 2 A, 878 mAh in 40 min ([record](approvals/riverX18-dell-fast.md#outcome-2026-12-31)). Done, by Alexander's word. In passing: its own end at a wall charger. Later: a daily end at about 90 % in place of 92 %, with the next change of the charging set; the 3000 mA step, which needs a warm and nearly empty battery, or a step between; other chargers; a start of the phone at a charger.
- [ ] **Switched off with the cable in, River should stay dark and charge** (Alexander, 2026-12-31). Today the cable starts it again after 15 to 30 s, and that cannot be prevented; the power chip names the cable as the reason, in 5 of 5 power-offs on 2026-12-31, so such a start can be kept dark ([research and steps](../../docs/research/river-off-charging.md), 2026-12-31). Since 2027-01-01 [a service](fixes/README.md#why-river-was-started-written-down-2027-01-01) writes down the reason at every start and what it would do; one restart so far, correct. Next: a start by the cable and one by the Power key in that log. The dark start itself needs approval.
  Since the same day the installed charging takes [wall chargers](approvals/riverX18-wall.md) and begins at every start, so this is worth doing now. To do, in this order: the start reason from five power-offs (no hands); a start of River at the wall charger; the dark start with a sign that it charges, and off again when the cable goes; a rule for a nearly empty battery.
- [ ] Tests: percentage and temperature shown in Phosh and `upower -d` (2026-12-10); the charging state right in the battery status, 309 of 309 samples ([record](approvals/riverX15-controller-charge.md), 2026-12-24). Open: the charging icon on the screen, looked at once. The learned capacity is dropped: the driver counts with 2500 mAh since 2026-12-30.
- [ ] Upstream: `Tested-by` on the QGauge and SMB5 series from river (kernel lists; disclosure). With it for the gauge: no resting sample in 55 min of s2idle, so without counting the percentage stands still ([log](logs/2026-12-10-charging-and-sleep.txt)).

#### Audio (weeks; river uses a Cirrus codec over SLIMbus, unlike other msm8953 phones)

- Rule: the generic msm8953 codec (`audio-codec@f000`) stays off, checked in riverX18 and riverX20. It is not wired on river, and its pins collide with river's: GPIO 68 is the CS47L35 reset, 63 and 94 the amp's IRQ and reset.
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
- [x] UCM2 profile: speaker, earpiece, headphones, mics. **config** Installed 2026-12-12; since 2026-12-27 with the call routes ([installed files](fixes/README.md)). The earpiece carried real calls on 2026-12-26 ([record](approvals/riverX18-outdoor.md)).
- [ ] The sound does not switch to headphones by itself: the profile does not use the plug detection, the output is chosen in the settings. With it, speaker first in the profile; the silent amplifier's battery cost has to be measured before, off the cable.
- [x] Voice calls: q6voice SLIMbus ports. **dts+drv** Sound in both directions on riverX18, 2026-12-26 ([record](approvals/riverX18-outdoor.md)).
- [x] Headphone plug detection in the kernel: passed by hand on riverX14, 2026-12-24, also with nothing playing ([record](approvals/riverX14.md#outcome)); in the daily kernel since riverX15. **port**
- [ ] Louder speaker, the proper way: Motorola's protection firmware inside the amplifier first, more gain only after it is shown to protect
  ([research and steps](../../docs/research/river-loudspeaker-protection.md)). On riverX18, 2026-12-26 ([record](approvals/riverX18-sound.md#outcome)): sound through it is clean at the unchanged 8.5 dB. The temperature it reports reacts to its calibration as expected (6.0 °C, 5.4 expected); whether it is right in degrees is not shown. Off in daily use.
  Next: a long run with it (step 6: music, notifications, sleep, sound server killed). More gain needs its own approval. riverX11 ([record](approvals/riverX11.md)), more gain without that firmware, is put aside.
- [x] **Automatic charging on riverX18**, 2026-12-26 ([record](approvals/riverX18-charging.md#outcome)).
- [x] riverX18 ends a charge by itself: 4190 mV, 4.084 V at rest, 2026-12-26.
- [x] The false charging fault after an interrupted charge (the guard kept the first starting temperature): mended in the [92 % kit](approvals/riverX18-92.md#outcome-2026-12-28), installed 2026-12-28.
- [x] A warning before the low-battery switch-off: [silent notices](fixes/README.md#low-battery-guard-2026-12-24), installed 2026-12-28 and shown on the phone. Open: seen in ordinary use.
- [ ] The percentage was far too high under heavy use (2026-12-28: about 43 % shown shortly before the switch-off, 22 % at rest later). Since 2026-12-30 it [follows the voltage](fixes/README.md#battery-percentage-that-follows-the-voltage-2026-12-30) and counts with 2500 mAh in place of 3047. **Still to be checked: one whole discharge down to the switch-off between two rests of 2 hours**, and the cold.
- [ ] SuperTuxKart hung the graphics chip (17 times in half an hour, 2026-12-28; the kernel recovered it). In a run by itself the hang was a false alarm: 0 in 5 runs with a longer waiting time ([results](../../docs/research/river-graphics-2026-12-28.md#results-on-river-2026-12-28)). That waiting time, 3 s, is [set at every start](fixes/README.md#settings-and-the-graphics-wait-2026-12-30) since 2026-12-30. Left: the kernel log read after real games. It was played on 2026-12-31.
- [x] Turning the screen after such a hang crashed phoc 0.59.0 and with it the session. Cause found: a missing check when an app's picture is gone ([part 7](../../docs/research/river-corrections-2026-12-28.md#7-graphics-chip-and-the-crash-of-phosh)).
  Repeated on the PC with phoc's own test program; with the check it keeps running and all 77 tests pass. Turned 16 times on River with the check in, no crash; [installed](fixes/README.md#mended-phoc-2026-12-28) 2026-12-28.
- [ ] GTK 4 apps lag. Per app, because no switch suits all ([measurements](../../docs/research/river-corrections-2026-12-28.md)): Console and Ptyxis on the graphics chip since 2026-12-28, [Settings](fixes/README.md#settings-and-the-graphics-wait-2026-12-30) since 2026-12-30 (28 pictures a second, before 15 to 18). Files gets slower on it, Software and Sound Level gain nothing. riverX20 was no faster in Settings' list of apps ([record](approvals/riverX20.md)). Next: the changed graphics drivers in Settings and Files; so far they were measured in the game only.
- [ ] The screen went black with Firefox and the keyboard, not the lock screen (2026-12-28, once). Nothing in the log. Looked for the same day: 16 turns by command, with Settings, the keyboard, Firefox and both, on the mended phoc: it did not come back ([part 7](../../docs/research/river-corrections-2026-12-28.md#7-graphics-chip-and-the-crash-of-phosh)). If it happens again, save the log before restarting.
- [ ] A quick swap of the USB port during a charge (cable back within about a second) is taken for a fault, "the chip does not charge, state 7", seen on 2026-12-26 with charging safely off. The driver had not noticed the swap either, so its state does not help; the kernel's count of plug interrupts does. A draft exists, not installed.
- [x] Charging above that: [to about 92 %](approvals/riverX18-92.md#outcome-2026-12-28), installed 2026-12-28. 95 and 100 % later, each with its own approval.
- [ ] The main back camera sometimes does not answer at a start (timeout on its control bus), and then no camera is listed: once in 24 starts of riverX12, once in riverX18's first starts. A restart helps.
  A [small service](fixes/camera/river-camera-retry) asks the camera again, at most three times; installed on 2026-12-31. Shown only when the fault comes back.
- [x] Recordings were too quiet (speech at arm's length about -48 dBFS). Since 2026-12-30 the bottom microphone is 24 dB louder, in software: about -28 dBFS, loud enough and clear by ear, also after a restart ([record](approvals/river-apps.md#speed-radio-recordings-and-one-whatsapp-call-2026-12-30)). WhatsApp calls on the loudspeaker use the top microphone at its normal level.
- [ ] Tests without SIM. Done: speaker, earpiece (river27, -12 dB cap), headphones, bottom/top/back mics, headphones after a 60 s sleep (riverX14, 2026-12-24, [record](approvals/riverX14.md#outcome)). Open: 10 min without xruns, the speaker after a sleep off the cable, and an ADSP restart, which needs its own yes because it also reaches the modem and Wi-Fi.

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
- [ ] AW8691 at i2c_2 0x5B (reset PMI632 GPIO 8, IRQ PM8953 GPIO 5): the pending AW8695 driver (v4) plus our AW8691 variant (ID 0x91). **Works in the daily kernel** since river29 (2026-12-12), with the stronger start since riverX15 ([felt](approvals/riverX14.md#outcome) 2026-12-24). Left: only the variant for upstream, with the report below. No version after v4 found on 2026-12-31.
- Rule: `pmi632_vib` stays disabled (Motorola deletes it on river). Checked in riverX18's device tree, kept in the [kernel guide](../../docs/guides/custom-kernel.md).
- [x] Tests: buzz felt by hand (river27, 2026-12-12), keyboard taps felt on 2026-12-26. The driver takes a rumble and a periodic sine, as `fftest` sends them (2026-12-31).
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
- [ ] Gauge scale and cell capacity: narrowed down, not settled ([notes](../../docs/research/river-gauge-scale.md)). A gauge that reads 1.44 times too low at every current is excluded (2026-12-24); a smaller cell fits best, not proven: 23 mAh per point in a discharge, 26.5 in the first whole charge (after half an hour of rest only), 30 for a new battery. Left: the whole discharge above, and the gauge against a known load of 30 to 60 mA without the cable.
- [ ] Sleep current differs between kernels, cause unknown: 84 mA with the first touch-gauge image, 51 mA with the second (2026-12-18, after a fresh start), about 51 mA on riverX12 (2026-12-20), 30.4 mA on river29 (2026-12-19). **Not measured on riverX18.** Next: one unplugged run of riverX18 with WhatsApp always on switched off, because that keeps the phone awake.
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
- [ ] **A WhatsApp call or message wakes a sleeping River** (wanted by Alexander, 2026-12-31). Today River stays awake for it. **First success on 2026-12-31:** one message and one call reached River asleep; the message sounded and vibrated, the call lit the screen ([result](../../docs/research/river-wake-on-call.md#first-try-with-a-message-and-a-call-2026-12-31)). With a filter in the Wi-Fi driver and shorter looks it slept 82 % of an hour undisturbed, and WhatsApp's connection stayed the same; in a longer run on 2027-01-01, 82 to 83 % in each of three hours. Not installed ([steps](../../docs/research/river-wake-on-call.md#whatsapp-the-same-wish-another-way)). Left: more messages and calls, the current of a night, then the install.
- [ ] Wake on incoming call or SMS from s2idle: the kernel switches the modem's interrupt off in sleep. A phone with the same chip was made to wake by a small change ([research and steps](../../docs/research/river-wake-on-call.md), 2026-12-31). First step: does ModemManager keep the modem over a sleep; on 2026-12-18 it was lost for about 21 s at 5 of 5 resumes. No hands. Then a test kernel, then outdoors with the SIM. **dts+drv**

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
- [ ] **Headset microphone and button:** the headset works on a laptop, River sees an open contact (2026-12-30, [record](approvals/river-apps.md#the-headsets-microphone-again-2026-12-30)). Paused until another 4-pole headset, or the same one under Android ([notes](../../docs/research/river-headset.md)).

#### SIM-dependent (later; no SIM in the phone since 2026-12-11)

- [x] GPS readiness, read-only (2026-12-10, [log](logs/2026-12-10-gps-readiness.txt)): ModemManager
  1.25.95 offers gps-raw/nmea and both A-GPS modes with XTRA; memshare loaded; geoclue has the
  modem source. Without a SIM the modem stays `failed: sim-missing`, so the outdoor test needs the SIM.
- [ ] GPS outdoors: **finds its position** on riverX18 (2026-12-26, [record](approvals/riverX18-outdoor.md#outcome)): first fix after 121 and 211 s, 18 and 25 s at a second start. Left: one run under open sky, and the position in GNOME Maps. Take the SIM along: whether it works without one is not tested.
- [x] Incoming call while awake, SMS from another number: 2026-12-26.
- [ ] Incoming call and SMS while suspended.

### Track 2: touch upstream (decided: all three, in order)

- [ ] **Tested-by on Luca Weiss's HX83112A series** (patchwork series 1149516): the checklist was run on river on 2026-12-10 and passed ([kernel.md](../../docs/upstream/kernel.md#results-on-river-2026-12-10)), except: a load with the screen off fails silently until the module is loaded again; two fingers as two slots were not captured in `evtest`. Still v1 on patchwork on 2026-12-31. Left: the reply, written and sent by Alexander.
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
- [ ] Light/proximity TMD3702 (0x49, IRQ GPIO 43): local polled driver, in the daily kernel. **new** **Proximity works since 2026-12-24:** the infrared emitter lacked its `pm8953_l10` supply ([riverX08](approvals/riverX08.md#outcome)). A hand on the glass is seen at near level 500; at about 3 cm it was seen on [riverX14](approvals/riverX14.md#outcome) but not on [riverX15](approvals/riverX15-daily.md#outcome). Light reacts to the room. Left: brightness in lux; the driver gives raw counts only.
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
- [ ] Autofocus VCM (LC898217XH) and module EEPROM (GT24P64B). **dts+drv** For the lens chip's sister LC898217XC a driver is [under review](https://patchew.org/linux/20260411-media-i2c-lc898217xc-initial-driver-v5-0-c71ddcf40bad@mainlining.org/20260411-media-i2c-lc898217xc-initial-driver-v5-2-c71ddcf40bad@mainlining.org) for Linux (v5, found on 2026-12-31). **The lens moves on River** since 2026-12-31, with a trial module: the chip answers at `0x72`, and its position follows nine commanded ones, the repeated ones alike ([values](../../docs/research/river-autofocus.md)). It needs the stock start sequence, which the pending driver lacks. Left: sharp pictures against the position, in daylight; a device tree node and the driver in a test kernel; and libcamera, which cannot move a lens with River's pipeline yet.
- [x] libcamera: `cam -l`, captures, gnome-snapshot. **config** `cam` lists and captures all three (river21b, river26). The Camera app took photos with all three and video with the main one on 2026-12-24, on riverX12, by a script in a dark room ([first run](../../docs/guides/river-camera-app.md#first-run-2026-12-24)). Daylight is an item further down. (libcamera refuses AI-assisted contributions; any sensor-helper patch is Alexander's own work.)
- [ ] Upstream: `Tested-by` on the tissot CAMSS/OV12A10 patches and on sensor drivers when posted.

### Shutdown hang

- [ ] **About 2 in 100 restarts into Motorola's fastboot hang during the shutdown**: 6 of 306 by 2026-12-24, none in 152 plain restarts; the phone comes back by itself after 36 to 38 s without USB. [Study](../../docs/research/river-shutdown-hang.md): in the best recorded case it stopped while the modem, Wi-Fi, USB or display was being stopped; which one is not known.
  From 2026-12-24 to 2026-12-31 the PC's USB log shows no such gap in 47 more restarts. Two plain restarts out of riverX20 on 2026-12-31 were dark for about 32 s in place of 17, not explained.
  Next: the study's light recorder in restarts that are needed anyway; no restart rounds of their own.

### Found in the riverX07 endurance run

- [ ] **Screen-off command fails now and then** (`sending DCS SET_DISPLAY_OFF failed: -110`). Old, also on
  river29: 9 of 40 shutdowns on each kernel. On riverX07 it hit 7 of 8 suspends and 2 of 40 plain
  screen-offs with full logs. The command goes out after the video stopped but before the display host is
  reset; why it only fails sometimes is inferred, not proven. No harm seen: the screen was reported on and touch
  bound after every cycle; flash, wear and sleep current were not checked. No fix needed before the
  install. In the second run it appeared in each of the 16 boots, first at a screen-off in 8 and at a sleep in
  8; all screen and touch checks still passed. Later: send screen-off and sleep-in from the panel's `disable` step, in its own test kernel.
- [x] **Sleeps without gauge readings**: explained and mended 2026-12-20. On USB the gauge rests and takes a new resting voltage, which is normal; the driver counted a window longer than its memory as fully sampled. The one-line fix is in [riverX12](approvals/riverX12.md) and every daily kernel since. On battery 5 of 5 sleeps were booked the same day, without errors ([timeline](device.md#timeline)).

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
- SAR sensor SX9331 (i2c_2 0x28): dropped 2026-12-31. It would only lower the radio power near the body.

### Track 6: community and documentation

- [ ] Nura v26.12 test report for river in pmaports issue 5102, written by Alexander. The testing
  period ended 2026-12-13 and no report is recorded here
  ([wiki-and-testing.md](../../docs/upstream/wiki-and-testing.md)); register on
  gitlab.nura.eco first (approval takes about a day).
- [ ] Nura: the Wi-Fi NV file, rmtfs A/B slot and tqftpserv findings as issues or MRs, written
  by Alexander ([pmaports.md](../../docs/upstream/pmaports.md),
  [rmtfs-tqftpserv.md](../../docs/upstream/rmtfs-tqftpserv.md)).
- [ ] Wiki river page status, agreed with ValPackett (BOE touch variant, fixes needed on v26.12).
- Standing rule: keep this worklist, `device.md` and `docs/roadmap.md` current after each session. An item is ticked only with a dated record.

### Closed: not feasible or no hardware

- [x] Fingerprint: Egistec ET516 on TrustZone-owned SPI; matching in a closed TZ app. **n/a** A research milestone, last in the [feature roadmap](../../docs/feature-roadmap.md), investigates the TrustZone route (desk research only, no hardware access).
- [x] NFC: only on XT1962-5; this is XT1962-4. **n/a**
- [x] IR: none on river. **n/a**
- [x] Plasma Mobile on Nura: **dropped 2026-12-17**, Phosh stays. Reached: simulated package transaction, staged package root, nested smoke test under Phosh with software rendering; no native session.
- [x] Mobian: **paused 2026-12-17**. Reached: a Debian trixie arm64 root on the TF card boots natively under the touch-gauge test kernel and returns to river29; firmware subset staged. No login, no Mobian interface ([timeline](device.md#timeline)).
- [x] FM radio: **works under Linux** (2026-12-12): the WCNSS firmware offers `APPS_FM`; the receiver is driven from userspace ([notes](../../docs/research/river-fm-2026-12-12.md)), its audio comes through the new INT_FM_TX DSP port (test kernel river31), and `scripts/river-radio.py` plays it live to the earphones or the loudspeaker with tune, seek and status ([guide](../../docs/guides/fm-radio.md); logs: [outdoors](logs/2026-12-12-river31-fm-live.txt), [tool](logs/2026-12-12-river31-radio-tool.txt)). Earphones are the antenna; reception is best outdoors. Open: the INT_FM_TX port in the daily kernel (in the candidate riverX07; install with a yes). A Phosh app is being adapted since 2026-12-24 ([everyday apps](../../docs/guides/phone-apps.md)).
- [x] **FM radio app on Phosh**: the weak sound was not the app; the lab tool was as weak indoors ([trial](approvals/river-apps.md#fm-radio-trial)). Outdoors with a headset as antenna 3 of 3 stations were good by ear on 2026-12-26 ([record](approvals/riverX18-outdoor.md#outcome)). On the loudspeaker loud enough and clean on 2026-12-30 ([record](approvals/river-apps.md#speed-radio-recordings-and-one-whatsapp-call-2026-12-30)).
- [x] **Video playback on Phosh** ([fix and measurements](../../docs/guides/phone-apps.md#video-playback)): both players show 1080p at 30 frames per second. Open: hardware decoding for VP8 and VP9, which would save power.
- [x] WhatsApp calls in both directions on the loudspeaker, incoming calls ring ([record](approvals/river-apps.md#whatsapp-calls-and-a-4-pole-headset-2026-12-27)).
- [ ] WhatsApp on a phone's screen: [the add-on](approvals/river-apps.md#whatsapp-on-a-phones-screen-2026-12-27) works on the real page; a call with it passed on 2026-12-30. Left: play a video sent in a chat, and send a photo, both by Alexander in passing.
- [ ] **WhatsApp video calls:** the other side's camera shows on River since 2026-12-31, seen in a call; the hardware video decoder was the cause of the black picture ([record](approvals/river-apps.md#a-whatsapp-video-call-2026-12-31)). The other side's shared screen can be shown at full size, by a test. Left: see that in a call, and sharing River's own screen: it works in 9 of 11 starts and freezes in the others ([record](approvals/river-apps.md#a-whatsapp-video-call-2026-12-31)); with the fix 13 of 13 worked. Firefox shared it in 6 of 6 tries without the fix. The fix is installed for the user since 2026-12-31: 7 of 7 tries in Firefox, no crash. Left: share in a call.
- [x] WhatsApp always reachable: [installed on 2026-12-30](approvals/river-apps.md#whatsapp-always-on-2026-12-30). Open: an answered call with it, without a question for the microphone; the battery cost of a whole day; sleep after it closed at a low battery.
- [ ] Camera app: photos in daylight with the back cameras free. Why the main camera gives only 1024×576 in the app is known since 2026-12-31: its driver has one mode, 1280×720, of which 1272×720 is left after the conversion to colour, so the next smaller standard size is taken.
- [ ] **Main camera at 12 MP.** The stock system's settings for this sensor, 4096×3072 at 30 and 2048×1536 at 60 pictures a second, were read from the copy of its vendor partition on 2026-12-31. **They run on River** since 2026-12-31, with a driver module loaded for one start only, not installed: 12 raw pictures at each size without an error, 30 a second at all three; finished in colour, 30 a second at 1920×1080 and 2048×1536, 7.5 at 4088×3072 ([record](../../docs/guides/river-camera-app.md#the-main-camera-at-its-full-size-2026-12-31)). Left: a real photo in daylight, the main camera in the Camera app, then the install.
- [ ] **FM kernel radio driver**: in the daily kernel riverX18 and used by the radio app. Passed on test kernels X03 to X06: 48/48 compliance, both RDS formats, idle sleep and wake, reader disconnect, a WCNSS restart with Wi-Fi down ([X03](logs/2026-12-13-riverX03-desk.txt), [X04](logs/2026-12-13-riverX04-suspend.txt), [X05](logs/2026-12-13-riverX05-unbind.txt), [X06](logs/2026-12-13-riverX06-wcnss.txt)). Station name and 6 texts outdoors on 91.3 MHz, 2026-12-26 ([record](approvals/riverX18-outdoor.md#outcome)).
  Left: 60 s with text updates and the counters read (593 FIFO overruns [before the fix](logs/2026-12-14-riverX06-rds-text.txt)), with a wire in the jack as antenna, on 97.7 MHz, not 95.9; and a WCNSS restart with Wi-Fi active. Not planned: the meaning of the raw integrity bits, which needs a reference receiver.
- [ ] **AM radio through a USB SDR stick**, waits for the stick (Alexander, 2026-12-12: his favourite AM station plays cumbias): the phone's FM chip has no AM band, so an RTL-SDR-type stick on USB-C OTG with a medium-wave antenna (long wire or loop), received with `rtl_fm` (AM mode) or an SDR app and played through PulseAudio. USB OTG works since 2026-12-18 (1 A limit); mind the stick's power draw while Linux cannot charge. Fallback: the station's internet stream. **config**
- [ ] **Debugging an ESP32 from River as a tool.** OpenOCD and GDB stopped a T-Beam at a breakpoint and let it run on, 2026-12-30 ([timeline](device.md#timeline)). [One command and a guide](../../docs/guides/esp32-debugging.md) since 2026-12-31: all 14 checks pass on River with a T-Beam, as on the PC. Left: an Arduino program, an S3 Nano (motors off), and River as the USB device of the board, which was stopped halfway.
- [x] **A start with the hub already plugged in lost it.** Done on 2026-12-31: a program of Nura switched the USB controller to "device" at every start; [one settings file](fixes/README.md#a-hub-stays-when-river-starts-with-it-2026-12-31) ends that, 2 of 2 starts kept the hub. Left, in passing: hub out and PC in after such a start.
