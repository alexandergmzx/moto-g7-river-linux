# River X08: why proximity does not respond

Prepared on 2026-12-18 at the desk. Release `7.1.3-riverX08-ge0cdf57eb7f8`.
**Booted on 2026-12-19: the emitter had no supply, and L10 feeds it.** See the [outcome](#outcome).

## Question

Proximity reads 97-107 counts covered, uncovered and with a hand at 3 cm
([log](../logs/2026-12-18-unplugged-and-handson.txt)). The light channels of the same chip
work. Does the infrared emitter have no supply under Linux, and is that supply `pm8953_l10`?

## What the paper evidence says

For the suspicion:

- The TMD3702 datasheet (ams, v1-04) gives the emitter's anode a pin of its own, LEDA, at
  2.8-3.6 V (3.0 V or more at 19 mA). The rest of the chip runs on VDD, 1.8 V. So the chip
  can answer, measure light and report a proximity value with a dead emitter.
- A steady value of about 100 that ignores covering, light and torch fits an offset of the
  chip's own electronics. The stock settings include offset calibration, which Linux does not do.
- Stock holds L10 at 3.0 V all the time: one user (the SAR sensor) in all 82 regulator
  snapshots of the Android harvest. At idle the only other rail it holds between 2.8 and
  3.6 V is L13, the USB PHY's. On Linux L10 has no user at all.

Against it, or open:

- No source shows LEDA wired to L10. The stock device tree has no node for this sensor, and
  the registry's `vdd` and `vddio` codes are undocumented.
- Sibling boards feed all their sensors from L10. River's accelerometer and compass work with
  zero users on L10. Either they hang on another rail here, or L10 is physically on.
- "Zero users" does not prove that L10 is off. The regulator driver sends nothing to the
  power processor for a rail it never enabled, so a state left by the bootloader or requested
  by the ADSP would stay. The script therefore reads L10's enable bit from the PMIC first.

Verdict on paper: plausible, not proven. If L10 reads on before the test, the suspicion is wrong.

## Source

Branch `river-testX08`, worktree `build/riverX08/linux`, two commits on river29's source
`8437cb0261ec`:

| Commit | Content |
| --- | --- |
| `56c24ca5a29e` | `tmd3702`: load-time parameters and the `proximity_detail` attribute |
| `e0cdf57eb7f8` | Device tree: `vled-supply` of the sensor is `pm8953_l10`; its 2.8-3.0 V limits are unchanged |

One kernel image; the variants are module parameters, chosen by reloading the module:

| Parameter | Values | Default |
| --- | --- | --- |
| `vled_mode` | 0 supply not touched, 1 on while loaded, 2 on during each proximity reading | 0 |
| `vled_uv` | 2800000-3000000 | 3000000, as stock |
| `continuous` | 0, 1 keep light and proximity measuring between reads | 0 |
| `drive` | 0-6: 2 to 14 mA | 5, 12 mA |
| `pulses`, `pulse_len`, `pgain`, `prate` | 1-64, 0-2 (4-16 us), 0-3 (1x-8x), 31-255 | 48, 2, 0, 31 |
| `offset_cal` | 0 none, 1 electrical, 2 electrical and optical | 0 |

Values outside these ranges are refused before the chip is written. 17 and 19 mA are not
offered: the datasheet accepts 2.8 V only up to 14 mA, and 19 mA needs the 3.0 V where L10 stops. The bit that keeps the
emitter at nominal instead of double current is always set. Each read of
`proximity_detail` makes one measurement and shows it with STATUS and 15 registers read back
while the chip measures.

## Build

`build/riverX08/build.sh` holds the full command: the options of
[riverX07](riverX07.md) without FM radio and `RPMSG_CTRL`, at low priority on half of the cores.

Configuration against river29's recorded one (`artifacts/river/river29/`):

| Difference | Why |
| --- | --- |
| Release name | |
| `CHARGER_QCOM_SMBCHG` off | No charger driver in test kernels. It is the PMI8950/8994 driver; River has no node for it, so it never did anything |
| `QCOM_PMIC_SEC_WRITE` gone | Helper selected only by that driver |

Modules: the same 845 names as river29. Device tree: one added line, `vled-supply`. No
charger node. No compiler warning.

| File under `build/riverX08/` | Bytes | SHA-256 |
| --- | --- | --- |
| `out/accept/ramboot-7.1.3-riverX08-ge0cdf57eb7f8.img`, test image, modules in memory | 32950272 | `c4c4119bc51feb67b303d12c43b11efe219c1485500cb24420477fcebf571c1f` |
| `out/accept/modules.sha256`, its 179 modules | | `05b9e72c420da8751d541e47be871321e8bba34f869ded1e8ea8f2018970e9c6` |
| `out/img/ramboot-7.1.3-riverX08-ge0cdf57eb7f8.img`, needs installed modules, not used here | 28477440 | `c4d59eee675dde7c2f88a43c18de58bef506c16edebc7ddd119267f0989ab99f` |
| `out/modules-7.1.3-riverX08-ge0cdf57eb7f8.tar` | 61419520 | `993cd791f2ff56403af3a388841f872a9166762662d4ffab05e755bd91251e4e` |
| `tmd3702.ko` (stripped, in both) | | `e12090f4ec0931f4352c7dc7502cc7ab16f2acefb8ee1c6ad7934d833adf3da5` |
| `out/build/.config` | | `fc3f1e42395bc6f2a651f9469e3cb9ebf522e8c9f52b3a06306676bf41956b3a` |
| `out/build/arch/arm64/boot/dts/qcom/sdm632-motorola-river.dtb` | | `b43311e331340225d8230a9757d56f23053ff3a7134d7e1dd7c693409c9b1b07` |
| `run-prox.sh` | | `f09e641c25ce0b3bae44b56f5c4153a4548f36e5a4291afd6fd13da901d6ef4d` |

`build/riverX08/pack-acceptance.sh` packs the test image as for X07, without cameras. It adds
`i2c_gpio` and `spi_gpio`, the sensors' buses, which that module selection misses.

Phone script and analyser: `tests/river-proximity/river_prox_phone.py` (`7fc1d03f0c0270b5d92a6a4bcf15f1de3653ee9ce44893625c6bcd47358e3c8a`) and
`analyse_prox.py` (`1a096f86dd5cc1329a1066aa01d6aae088f266158c4d2a61bb461f7d4dad20dc`).

## Host tests, 2026-12-18

- `tests/river-proximity/test_driver.py`, 6 of 6: the real driver source against a simulated
  chip and supply. With the defaults it makes the same register writes as river29's driver.
  Every variant stays in range; the chip sleeps before its supply goes off, also after a
  failed calibration; bad parameters write nothing.
- `tests/river-proximity/test_prox.py`, 21 of 21: the phone script and the verdicts against a
  simulated phone, including early stops and the restore after them.
- `run-prox.sh` against stand-ins for `ssh` and `fastboot`: normal run, `--stay`, wrong slot,
  battery refusal and a stop on the phone; each ended in the expected state.

Not tested: everything that needs the phone, including the boot of this image.

## Limits

- Supply: only L10, only 2.8-3.0 V, which are its existing limits.
- Chip: only address 0x49, only registers and values the datasheet documents.
- PMIC: reads of at most 7 registers in each of the blocks of L10, L6 and L22, no write. L6
  (always on) and L22 (off without cameras) show what "on" and "off" look like.
- No GPIO or pin-state read, no I2C scan, no sound, no torch, no charger driver.
- Nothing is installed or flashed.

## Hands-free part

About 15 minutes with the boots. Phone on USB, **lying face down** on a table, so that there is
something to reflect the light. Someone lays it down once (10 s).

```sh
build/riverX08/run-prox.sh --desktop     # checksums and tools only
build/riverX08/run-prox.sh face-down     # or "unknown" if nobody laid it down
```

1. RAM boot through Motorola's fastboot and the lk2nd force-fastboot build.
2. L10, L6 and L22 are read before anything is changed.
3. `iio-sensor-proxy` is stopped. Two passes over 15 variants, 40 readings each: without the
   supply at 2, 12 and 14 mA, calibrated and continuous; L10 at 2.8 V; L10 at 3.0 V at 2, 12
   and 14 mA, with a long sample time, 4x gain, calibrated and continuous; L10 per reading;
   and the defaults again after L10 was switched off.
4. The default module and `iio-sensor-proxy` are put back, then the phone returns to river29.

The emitter counts as working when the reading follows its current: 14 mA at least 20 counts
and six times the scatter above 2 mA, in both passes. The verdicts:

| Verdict | Meaning |
| --- | --- |
| L10 FEEDS THE EMITTER | No response without L10, a clear one with it, and the PMIC shows it off, then on |
| L10 MATTERS | The same response, without the PMIC's confirmation |
| NOT L10 | The emitter already works without the request: look at offset and near level |
| NOT L10 ALONE | L10 reads on, the phone was face down, still no response: another rail or a setting |
| INCONCLUSIVE | The passes disagree, the pose was not confirmed, variants are missing, the settings read back wrong, or L10 changes the reading but the drive current does not (saturation) |

## Hands-on part, 2-3 minutes

Released by the outcome below. The supply stays on once requested, so the test runs with the
variant that keeps it on:

```sh
build/riverX08/run-prox.sh face-down --stay on30-d5
build/handson/pc/run-round.sh proximity-a 60      # cover and uncover, 25 s, buzz cues
build/handson/pc/run-round.sh proximity-b 60      # hand at 3 cm
python3 build/handson/pc/analyse_proximity.py build/handson/results/<folder>
```

Pass: part a passes as defined in its analyser. Part b is recorded. The near level of 150 is
provisional; the analyser suggests one from the readings. Afterwards a reboot returns to river29.

## Stop rules

- The [battery rule](README.md): 3.80 V estimated and USB before the boot. The phone script
  stops below 3.75 V estimated or above 42 °C.
- Any kernel warning (except the known display clock one), I2C error, change of a remote
  processor, failed reading or failed module load ends the run and restores. If the PMIC refuses
  an LDO block in the first reading, that block is not read again and the run goes on without
  it; a refusal after that ends the run.
- A failed boot or a slot other than a ends the run.

## Way back

Any reboot returns to river29; the script does it by itself, also after a stop, unless
`--stay` was given. A kernel crash reboots by itself after up to 2 minutes (corrected 2026-12-19: the installed system sets `kernel.panic` to 120 s). A silent hang needs Power held 10-15 s.

The way back handles a restart that stops in Motorola's fastboot (2026-12-19): one
`fastboot reboot`, then it waits again. Tested against a simulated phone only.

## Approval

RAM boot, module reloads and register reads are covered by the
[standing authorization](README.md). A fix in the daily kernel needs its own record.

## Outcome

2026-12-19, RAM boot, phone face down, 30 variants of 40 readings, no I2C error, returned to
river29 by itself. The script printed `INCONCLUSIVE: the two passes disagree`. Read by hand, the
answer is clear: **L10 feeds the infrared emitter, and the emitter works.**

| Face down | L10 off (pass 1, before its first request) | L10 on, 3.0 V |
| --- | --- | --- |
| PMIC enable bit of L10 | `0x00` | `0x80` |
| Drive 0, 2 mA | 101 | 57 |
| Drive 5, 12 mA (default) | 103 | 780 |
| Drive 6, 14 mA | 103 | 985 |

- Without the supply the reading ignores the drive current. With it, it follows the current in
  both passes, with a scatter of about +-15 counts. 2.8 V gives the same as 3.0 V.
- Longer sample time, calibration and continuous mode change nothing that matters with the supply
  on; 4x gain gives 3004.
- **Why the script was not satisfied:** its second pass expected the variants without supply to
  read low again. L10 never went off after its first request: the PMIC still showed `0x80` after
  Linux had dropped it, and the "off" variants of pass 2 read 780. Why the power processor keeps
  the rail on is not known; another processor may hold it. Until a restart, "off" cannot be
  tested twice.
- It follows that switching the supply per reading saves nothing here. Stock holds L10 at 3.0 V
  all the time. Candidate for the daily kernel: supply on while the driver is loaded.

Not shown yet: that the reading falls when nothing is in front of the sensor. The 780 may
contain light reflected inside the phone's own glass. That is the hands-on part, with variant
`on30-d5`; the near level follows from it.
