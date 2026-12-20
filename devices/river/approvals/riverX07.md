# River X07: the next daily kernel as a test candidate

Source assembled and image built on 2026-12-18. Release `7.1.3-riverX07-gf0fabe2762f9`.
**Booted on 2026-12-19: the hands-free part is done** ([outcome](#outcome)). The hands-on part and the
unplugged runs are open. Not installed.

## Source

Branch `river-testX07`, worktree `build/riverX07/linux`, head `f0fabe2762f9`.

| Commit | Content |
| --- | --- |
| `530c641776f4` | Start: `river-fm-x06` (river29, FM receiver, Madera wake fix, gauge follow-current, OCV lookup in degC) |
| `005544cdf5c5`, `b063452fee82`, `55c0e74d05c5` | Touch follows the panel (cherry-picks of `78444fe6dd55`, `84c0f3e179de`, `7ef15a8cc294`) |
| `1a0174f05bab` | Gauge: empty or failed windows discarded, sleep booked before a good-OCV anchor, `sleep_empty_ms` and `sleep_anchors` |
| `0f4a499f62d4` | Gauge, from the review: the 3 % floor stays while a window is missing (some resumes) |
| `f0fabe2762f9` | Gauge, from the review: each OCV anchor is looked up at one temperature |

Checked against the tree tested on the phone (`river29-touch-gauge`, `d98d88201c5c`):

- The touch driver, its Kconfig entry and the panel link in the device tree are identical.
- The gauge driver differs in three places. The two review fixes above, and X07 looks up
  the OCV table in degC
  (`temp_decidegc / 10`); the tested images passed decidegrees and always got the 50 C table.
  The starting percentage can therefore be lower than theirs at the same voltage
  (22.5 instead of 26.0 % at 3.75 V, 25 C). This combination has not run on the phone.

Other checks: `irq-madera.c` is identical to `river-madera-pm`; no PMI632 charger code or
device tree node, `CHARGER_QCOM_SMB2` off as in river29 (for `CHARGER_QCOM_SMBCHG` see the image
check); speaker, earpiece, headphone and
microphone caps unchanged from river29.

## Build

The build script starts from Nura's configuration, so every River option must be named.
The output folder must be an absolute path: `make -C` resolves a relative one inside the
source tree, without the prepared configuration.
The plan's shorter command would have left out sound, sensors, cameras and FM.

```sh
scripts/river-build-test-kernel.sh build/riverX07/linux -riverX07 "$PWD/build/riverX07/out" \
  --blacklist radio_wcnss_fm \
  --cmdline-extra "panic=10 qcom_qg.follow_current=1" -- \
  -m SLIMBUS -m SLIM_QCOM_NGD_CTRL -d SLIM_LADDR_TEST \
  -m MFD_MADERA -m MFD_MADERA_SPI -d MFD_MADERA_I2C -e MFD_CS47L35 -d GPIO_MADERA \
  -m REGULATOR_ARIZONA_MICSUPP -m SND_SOC_RIVER_MADERA -m SND_SOC_MADERA_SLIMBUS \
  -m SND_SOC_CS35L41_I2C -m SPI_BITBANG -m SPI_GPIO -m I2C_ALGOBIT -m I2C_GPIO \
  -m INPUT_AW8695 -m GENERIC_ADC_THERMAL -m TMD3702 -m MMC5633 \
  -m VIDEO_OV12A10 -m VIDEO_S5K4H7YX -m VIDEO_S5K5E9 -m RPMSG_CTRL \
  -e MEDIA_RADIO_SUPPORT -m RADIO_ADAPTERS -m RADIO_WCNSS_FM -d RADIO_WCNSS_FM_TEST_HOOKS
```

| File under `build/riverX07/` | Bytes | SHA-256 |
| --- | --- | --- |
| `out/img/ramboot-7.1.3-riverX07-gf0fabe2762f9.img`, normal RAM image, needs installed modules | 28497920 | `3d68160d72d472f1b11e8b4d5b4b51be8fdedb5f690a9331dfa582410ca42fbf` |
| `out/modules-7.1.3-riverX07-gf0fabe2762f9.tar` | 61952000 | `8a6c581fc1b461dd1b6827cbf8b4e0d5065eae863bec0e6f68d7ffb97ca6ead7` |
| `out/accept/ramboot-7.1.3-riverX07-gf0fabe2762f9.img`, acceptance image, modules in memory, repacked | 33132544 | `96cbe2b6240e59189fd959bacb0ebffd6ff9688754c30ff792c6c1fd68ca83f3` |
| `out/accept/modules.sha256`, its 182 modules | | `de521443aabfca6f1dbd8cab8a0d0708fea8d3fc97c8c0e12784bc6dfc77d21f` |
| `out/build/.config` | | `fee130c134a5ec43f42f196faebc4618b76d957b53ba1e9d9e60daa778e3a58f` |
| `out/build/arch/arm64/boot/dts/qcom/sdm632-motorola-river.dtb` | | `d21a3fbb7896bfa44a9ecdd2a467fd0115650d9dd971529e2e08bb543a3fc63c` |
| `acceptance.sh` | | `c2f57167564a4475ae1a34c2642cfc093d87d2d8742eaf52442a30a052e6331c` |
| `accept-phone.py` | | `f5d13207aa2df105eede72dd63ea8e0417e107b182092cdd89a8a3f549e27624` |

Both images hold the same kernel and device tree. The acceptance image is packed by
`build/riverX07/pack-acceptance.sh` like the touch-gauge images: a hook in the initramfs
copies its modules into a tmpfs over `/usr/lib/modules`, so nothing is installed. It leaves
out the camera modules, because with them it exceeds the 32 MiB limit set for these images.
Other modules that river29 loads are missing too, among them Bluetooth, the video decoder, the
flash LED and `arizona_micsupp`: the acceptance run says nothing about those.

### Acceptance image repacked, 2026-12-18

The first acceptance image (`e047e3083dfc9a79a29fe77e2a5aa4e439c57b50848fb39ed4c10005092ed420`,
never booted) had the sensor drivers but not the two buses they sit on, so the motion, compass
and light/proximity sensors would have been missing. `i2c_gpio` and `spi_gpio` were added, with
the modules they need (`i2c-algo-bit`, `spi-bitbang`), from the same build; nothing was compiled.
The old image is in `build/riverX07/out/accept-superseded-no-sensor-buses/`. Do not boot it.

Old and new image compared, unpacked:

- Kernel and device tree: the same bytes, equal to the build output. Command line and load
  addresses are the same. The header differs only in the ramdisk size and the content checksum.
- Initramfs: the first archive has the same bytes. In the second, no file was removed. Added: the four
  modules and their folders. Changed: only the index files `modules.alias`, `modules.dep`
  and `modules.symbols` with their binary forms; the text forms only gained lines, all for
  these four modules.
- All 182 modules match the archive; the 178 old checksums are unchanged. The module index
  resolves the names of both buses and of the three sensor chips to their drivers.

Image check, 2026-12-18:

- Configuration: equals X06's except the release name and `RADIO_WCNSS_FM_TEST_HOOKS`, now
  off. Against river29 it adds only FM radio with its automatic tuner modules, `MEDIA_ATTACH`
  and `RPMSG_CTRL`.
- Modules: 860, the same list as X06; river29's 845 plus the FM driver, 13 tuner modules and
  `rpmsg_ctrl`. Every module in the acceptance image matches the archive.
- `CHARGER_QCOM_SMBCHG` is built in (`=y`), as in river29. It is the PMI8950/8994/8996 charger
  driver and binds only to `qcom,pmi8950-smbchg`, `qcom,pmi8994-smbchg` or `qcom,pmi8996-smbchg`.
  River's device tree has no such node, in river29 or here, so the driver never starts. Not
  worth a rebuild; riverX08 and riverX09 leave it out.
- Device tree against river29: only the touch `panel` link and the `INT_FM_TX` audio link
  were added. No charger node; `pd-disable` is still set on the USB-C connector.
- Initramfs: the same file list as X06's image apart from the release name.
- Compiler warnings: the same three as X06, none in the changed drivers.

The FM module stays blacklisted as in X06 and is loaded by name for its test. Whether it
loads by itself in daily use is decided before the install record.

Review of the source, 2026-12-18: two gauge defects fixed (see the commit table), none found
in the touch, device tree or configuration changes.

## Host tests, 2026-12-18

On this source: gauge sleep and anchor replay 5 of 5, gauge capacity replay, gauge comparison
7 of 7 and FM command line 16 of 16 passed. The changed drivers and the device tree compile
without warnings. The tracked tests do not cover the degC conversion. A one-off
replay with River's OCV tables did: one anchor at 3.686 V read 8 % at 32 °C and 12 % at 33 °C
before the fix and 8 % at both after it; the floor fell from 3 to 0 % after an empty resume
before the fix and stayed at 3 % after it.

## Procedure

Unattended, about 55 minutes. Phone on USB, jack cabled to the PC's line-in, started from
river29 or from Motorola's fastboot:

```sh
build/riverX07/acceptance.sh --check   # desktop only: checksums and tools
build/riverX07/acceptance.sh           # add --stay to leave riverX07 running for Sitting B
```

Each boot goes through Motorola's fastboot and the lk2nd force-fastboot build, from RAM.
`scripts/river-battery-check.sh write` runs before each boot and each sleep.

1. Control boot, then ten repeat boots. Each checks the release, modules against the build,
   failed services, touch, sound card, Wi-Fi, modem, gauge, charger absent and the kernel log.
   After each boot a separate stage checks that the motion, compass, light and proximity sensors
   are present, and that the last three give a value. A missing sensor is a FAIL but does not
   end the run. A value from the proximity sensor does not show that it senses anything.
2. On the last boot: 20 display cycles with touch still bound.
3. Timed suspends on USB of 120, 540 and 900 s.
4. `scripts/river-apply-fixes.sh --check`: fixes 1 to 3 present. Fix 4 always reads
   "refused" on a self-built kernel.
5. Percentage in `upower -d`, compared with the gauge.
6. Speaker caps line in the kernel log. One step above the cap is written straight to the
   speaker, earpiece and headphone controls with nothing playing; the kernel must refuse it.
7. FM compliance run, then 60 s of 97.7 MHz through the line-in. The room stays silent.
8. One 60 s suspend with the FM driver loaded. The driver refuses to suspend while the
   receiver is on, so this also shows it was switched off.
9. Return to river29.

Logs: `build/riverX07/accept-<date>/`, one per stage, plus `summary.txt` with PASS or FAIL
lines. The script was rehearsed only against simulated phone answers, the sensor stage included.

## Pass and stop

Pass: every line in `summary.txt` reads PASS. That means zero failed services and touch bound
and the sensors present on every boot; every sleep wakes within 5 s of its time and is booked in
the gauge; no Madera warning; no kernel warning except the known display clock one; FM compliance
48 of 48 and programme audio in the recording.

Stop: a failed boot, the [battery rule](README.md) (below 3.80 V estimated the script does
not boot again), a control above its cap, or a UPower critical action. The voltage guard is
the acting protection, not the percentage; UPower's values are recorded.

Not covered: touch by finger, audible speaker sound, cameras, Bluetooth, readings of the sensors
while the phone moves, unplugged use. Sitting B and
Night 2 cover touch, speaker and unplugged sleep.

Known limits:

- The percentage restarts from the boot voltage after each reboot.
- A sleep the gauge has no readings for is recorded as time only. Its charge is not counted;
  the log marks it with NOTE.
- On USB an early wake from another source was seen once on the touch-gauge image. Here it
  counts as a FAIL and needs a look at the log.

## Way back

Nothing is flashed or installed, so any reboot returns to river29. The script does this by
itself after a stop if it can reach the phone. A kernel crash reboots by itself after up to 2 minutes (corrected 2026-12-19: the installed system sets `kernel.panic` to 120 s). A silent
hang needs Power held 10-15 s.

The way back handles a restart that stops in Motorola's fastboot (2026-12-19): one
`fastboot reboot`, then it waits again. Tested against a simulated phone only.

## Approval

The RAM boots and the acceptance run are covered by the [standing authorization](README.md).
Installing riverX07 as the default needs Alexander's explicit yes and its own record.

## Outcome

2026-12-19, hands-free part, two runs. Nothing was installed and the phone came back to river29
by itself both times.

**First run: stopped at the ninth repeat boot.** Nine boots passed every check. The restart after
the ninth did not reach Motorola's fastboot: the phone hung during the shutdown and was back on
river29 after 38 s. This is an [older fault](../worklist.md#shutdown-hang), seen three times before
riverX07 existed, once when leaving river29. A later
[comparison](../worklist.md#shutdown-hang) of 40 restarts each from riverX07 and river29 had no
hang on either, so riverX07 is not shown to be worse.

**Second run: every stage passed except `fm-audio`**, so the script says `RESULT: FAIL`.

| Stage | Result |
| --- | --- |
| Control boot and ten repeat boots | 11 of 11, sensors and buses each time |
| Display off and on | 20 of 20, touch bound each time |
| Suspend 120, 540, 900 s on USB | on time; the gauge booked each resume without an error. In the 540 s sleep it had no current readings: time booked, no charge |
| Percentage | kernel and UPower agree, 72 % |
| Volume caps | one step above each cap refused |
| FM driver | `v4l2-compliance` 48 of 48; module idle afterwards; suspend refused while the receiver is on |
| FM sound, 97.7 MHz | **failed the script's limit, good by analysis** |
| Kernel log | no warning at all, also not the known display clock one |

`fm-audio` asks for 15 dB over the silence before it and found 11.6. The 3 s silence recording
holds a short louder part at one point: its median is -65 dBFS, its average -55. Against the median the programme is
22 dB louder. It has the spectrum and level changes of a programme, no gap longer than 50 ms and no
overrun. Nobody has listened to it yet. The limit should use the median.

**First endurance run:** 225 of 600 minutes, 6 boots, 24 rounds of five screen cycles and a timed sleep, every
check passed. It ended when the seventh restart [hung](../worklist.md#shutdown-hang). Two kinds of log
lines from it are [explained in the worklist](../worklist.md#found-in-the-riverx07-endurance-run);
neither blocks the install, but a short unplugged run is needed first.

**Second endurance run, passed 2026-12-20:** 592 minutes on USB, 16 boots, 64 rounds of five screen cycles and a
timed sleep (22 of 120 s, 21 of 540 s, 21 of 900 s). No failed check and no top-up. All 16 restarts into
fastboot were clean, 15 of them from riverX07 after 30 to 44 minutes of use, each with the shutdown recorder on.
Estimated voltage 4.04 to 4.10 V, battery 25 to 26 °C. After each sleep the percentage was within two points of the
voltage table; right after a boot it read up to six points higher and then settled. The run was
on the cable, so it says nothing about standby use.

Not covered: microphones. This image lacks `arizona_micsupp`, so recordings made on it are only
noise (found with [riverX10](riverX10.md#outcome)). Bluetooth and cameras are missing as well.
