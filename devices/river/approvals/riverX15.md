# River X15: riverX14 with the charger and the battery display fix

Approval: approved

By Alexander on 2026-12-24, for the hands-free acceptance below only: from RAM, charger never armed.

Built on 2026-12-24. Release `7.1.3-riverX15-gdfd7223a42f1`: [riverX14](riverX14.md) plus the charger parts of
[riverX13](riverX13.md), with the driver version of the [charge controller](riverX13-controller-charge.md), plus the
[battery display fix](../../../docs/research/river-charging-display.md). Runs from RAM only. It ran once, without charging ([outcome](#outcome)).

This record asks for one thing: the hands-free acceptance below. It never arms the charger, so it charges nothing.
Charging on riverX15 needs its own record.

## Source

Branch `river-testX15`, worktree `build/riverX15/linux`:

| Commit | Content |
| --- | --- |
| `372bf99ac0a7` | riverX14, the base: proximity supply, plug detection, vibration option |
| `08b90b209d38` | Merge of `river-charge-controller` (`641b5d01ca5a`): riverX13's charger series, node on, 300 mA, 4.20 V, plus the controller's driver change (pause, not stop for good, when the chip holds the charge). No conflict; only the river device tree changed on both sides |
| `dfd7223a42f1` | The display fix, picked from `64ad6b759f0d`. `qcom_qg.c` is that commit's file |

Every changed file except the river device tree is identical to the side it comes from (host test).

### Rules of the charger, unchanged

- The module does not load by itself: `qcom_smbx` is on the block list of the command line, as on riverX13. **Difference to riverX13:**
  there the module was not in the test image at all. Here it is, with its index entry, so the block list itself is tested.
  A dry run of `modprobe` on the image's index, asked for the charger's device: nothing loads with the block list, the driver loads without it.
- Without `river_arm=1` the probe leaves before it reads or writes a register or registers a supply. The parameter is off by default
  and fixed after loading.
- Never written by the driver: `0x1090` to `0x10a3` and `0x4809`. Bit 7 of `0x1651` is never set; the start table asks for 0,
  which it already is on River, so nothing is written for it.
- Sound: all 39 cap lines, `river_cap_sx_volume()` and `river_amp_late_probe()` are riverX12's.

## Build

`build/riverX15/build.sh`: riverX14's options, plus `-m CHARGER_QCOM_SMB2`, `qcom_smbx` on the block list, and `oops=panic`.

| Compared with | Configuration | Device tree | Modules |
| --- | --- | --- | --- |
| riverX14 | release name, `CHARGER_QCOM_SMB2=m` | charger node; float 4.20 V and 300 mA instead of 1.5 A in the battery node; renumbered phandles | 861, was 860: `qcom_smbx.ko` new. `qcom_qg.ko` has the display fix. Eleven others, ten for HID devices and `sm5708-power.ko`, differ only because `struct power_supply_desc` has a new member. riverX13 has the same eleven |
| riverX13 | release name | one added line, `vled-supply` | the same 861 names. Code differs in `tmd3702`, `aw8695`, `snd-soc-river-madera` (riverX14), `qcom_smbx` (controller) and `qcom_qg` (display) |

- Command line compared with riverX14: `oops=panic`, and `qcom_smbx` on the block list. Compared with riverX13: a second `panic=10`, as on riverX14.
- `oops=panic`: a kernel oops restarts the phone, into riverX12, where riverX14 would go on. The driver ends a charge on a panic, and the charging kits check for it.
- The same three compiler warnings as riverX12 to riverX14, all in code River does not use.

| File under `build/riverX15/` | Bytes | SHA-256 |
| --- | --- | --- |
| `out/accept/ramboot-7.1.3-riverX15-gdfd7223a42f1.img`, test image, modules in memory | 33144832 | `892f17398f74609696267ca0b6567c37c1341eed981442ecae4cb0fa27782534` |
| `out/accept/modules.sha256`, its 183 modules | | `897db0ea22a6d03f9b3bfaab269261a7e7bdb1d6959ddd20f111247f0fb60786` |
| `out/img/ramboot-7.1.3-riverX15-gdfd7223a42f1.img`, needs installed modules, not used here | 28493824 | `45ab280884d4c80da3f68f4af0f6df3a91d840ba6aa0e32c9c2cc9375dd10a5e` |
| `out/modules-7.1.3-riverX15-gdfd7223a42f1.tar` | 62044160 | `69ee06a518ca6901edf15a2ad495f0a135408b65154a73215e00ea3bdb661096` |
| `out/modstage/…/power/supply/qcom_smbx.ko` | 71793 | `373e5f9995ee33ceb578c9597b82d3be43db334ccc6c87eec6e953bb37918ca1` |
| `out/modstage/…/power/supply/qcom_qg.ko` | 39121 | `2025e1b9dbac8bdb648585a814ed9369cbef953b560e5e45bce3285a950322b3` |
| `out/build/.config` | | `b5804317ec715b93efcb52cab3f88eb7fabdbcc96d851a68b35427f1dad5995e` |
| `out/build/arch/arm64/boot/dts/qcom/sdm632-motorola-river.dtb` | | `8b54c4be91d22ecaea4b3c288ad871660fff79c800410137a767a159e30d7474` |
| `SHA256SUMS`, the scripts of this kit and the reused ones | | `da97acb8937a5880beecba9f0c995b97c752e0bab177d498aa811d2e2dd8a70c` |

The test image is 409600 bytes below the limit of 32 MiB. Before it contacts the phone, `acceptance.sh` checks the image, the module list,
the lk2nd loader, every script in `SHA256SUMS`, and `SHA256SUMS` itself against this table. After an edit of a script:
`build/riverX15/sums.sh`, then its new sum goes in this table.

## Acceptance

About 8 minutes, nobody needed, silent in the room. Phone on USB with riverX12 running, 3.5 mm cable from its jack to the PC's line-in,
the PC's audio services running.

```sh
build/riverX15/acceptance.sh --check    # PC only, works with this draft
build/riverX15/acceptance.sh            # needs "Approval: approved" in the record, returns to riverX12
```

Stages 1 to 10 and the way back are [riverX14's](riverX14.md#hands-free-part): boot, sensors, plug, caps, a 60 s sleep, plug and sensors again, the tone
at 80 and 100 %. New:

- **`tone`, volume:** the round refuses, before it changes the volume, if the volume to put back cannot be read in three tries.
  The verdict is PASS only if the headphone volume and mute were saved, put back, and read back the same.
- **In the boot stage:** exactly one enabled charger node, the expected one. The module is present in `/usr/lib/modules` with the recorded sum and
  its index entry, is on the block list, and is **not loaded**; no charger supply; an oops restarts the phone; battery status "Discharging".
- **`charger`, after the tone:**
  1. The same checks again, now also after a sleep. Then `0x1042` must read 00, `0x1006` no charging state, at most 50 mA into the battery.
     The 74 charger registers of riverX13's run 2 are read, one at a time.
  2. `insmod` of the module from the image, **without a parameter**. `river_arm` must read N, the log must say "not armed … charger not touched", no
     device may be bound, `0x1042` 00 and no charging as above, still no charger supply, battery status "Discharging".
  3. `rmmod`, always, also after a failure. The module is gone, `0x1042` 00, all 62 settings as before; the 12 status registers may change and are printed.

### Which battery status to expect

**"Discharging" in both cases, not "Not charging" with the unarmed driver.** The gauge asks the supply `pmi632-charger`. The driver registers that
supply only when armed; unarmed, its probe leaves before. So the gauge finds nobody to ask and answers as today. That is the row "Charger driver not
loaded" of the [study](../../../docs/research/river-charging-display.md#answer), and its host test "no charger supply". "Not charging" can appear only with the armed
driver and charging off. This acceptance therefore shows that the fix does no harm without a charger supply. It does **not** show the fix at work.

## Limits and stop rules

- `river_arm` is never given and no file of the kit can write a confirmation. Nothing installed or flashed.
- The run stops and goes back to riverX12 if charge enable is not 00, if a charging state or more than 50 mA into the battery shows, if
  a register does not read, if `river_arm` does not read N, or if the module does not unload.
- riverX14's: V_est below 3.75 V, above 42 °C, a slot other than a, a control above its cap, a kernel warning (only the known display one is allowed).
- It refuses to start without approval, while another phone run is active on the PC, or while a charger module or another run's unit is on the phone.

## Way back

Any restart returns to riverX12. The script sends one whenever the phone answers as riverX15, also when the link comes back late, for up to
150 s without an answer and at most three times, 30 s apart; riverX14's kit asked only once. If it stops in Motorola's fastboot, the script sends one `fastboot reboot`. A kernel crash
restarts by itself. A silent hang needs Power held 10-15 s.

## Host tests, 2026-12-24

`python3 tests/river-x15/test_x15.py`: 38 of 38. They cover the origin of every changed file, the caps, the registers the driver can reach, configuration, device tree,
modules and image, the phone helper on made-up files and registers with 24 faults around the charger, the tone round, its volume and its verdict, and `acceptance.sh`
against stand-ins for `ssh` and `fastboot`, with failures, refusals, missing approval and the way back, also after a lost link.

`python3 tests/river-x15/run_suites.py`: 8 of 8. The existing suites, unchanged, on this kernel tree: the charger driver with its pauses and the hardware dead-man
(31 shared and 19 own scenarios, about 52000 runs with bus errors), the unarmed probe, the controller (69 and 7 tests), the display (13 and 8 cases), and
the gauge (3 suites).

Both run in the closed namespace of the controller's tests: no network, no sound device, no real `ssh`, `fastboot` or `insmod`. Not usable:
`tests/river-charger/test_disable.py` is older than the hardware dead-man and does not compile riverX13's driver either; `charge-stops/test_limits.py` needs
the test limits of another driver version.

## Not shown

- Whether riverX12 would keep a volume that was not put back. If the `tone` stage says "volume not put back" or the round did not end,
  check the headphone volume on the phone before listening: it may be at 100 %.
- Anything on the phone.
- The display fix with a charger supply ("Not charging", "Charging"), the controller, and any charge on riverX15. The charging kits name riverX13's
  release, image and module and refuse riverX15; its `qcom_smbx.ko` is another file, with the same source as the controller's.
- riverX14's sitting (plug, hand at the sensor, vibration, rotation) is not part of this kit.
- As on riverX14, the battery checks read the USB input voltage. On riverX13 such reads sometimes dropped the input for about 0.1 s.
  The charger stage reads no USB voltage or current.

## Outcome

**Passed on 2026-12-24, all 12 stages, first run.** Boot, sensors, plug, caps, a 60 s sleep, both tones (-43.1 and -31.0 dBFS at the line-in), volume put back.
The charger module stayed out by the block list. Loaded without `river_arm` it said "not armed", bound to nothing, registered no supply, and left all 62
settings as they were; charge enable read 00 before, during and after. Battery status "Discharging" as expected. Back on riverX12, charging off, 4.004 V.

Next: a record of its own for charging on riverX15.
