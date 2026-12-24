# River X14: riverX12 with proximity, plug detection and a stronger vibration start

Built on 2026-12-24. Release `7.1.3-riverX14-g372bf99ac0a7`: the daily [riverX12](riverX12.md) plus three things that
each ran alone before. Runs from RAM only. One boot then covers all the checks by hand that are still open.

| Part | From | Seen so far | Open |
| --- | --- | --- | --- |
| Supply of the infrared emitter, L10 at 3.0 V, on while the driver is loaded | [riverX08](riverX08.md#outcome) | Face down 780 counts, without the supply about 100 | A hand, and the near level |
| Headphone plug detection | [riverX09](riverX09.md#outcome) | Plug seen at rest, also after a sleep | Plug moves, with and without sound playing |
| Stronger vibration start, off by default | [riverX10](riverX10.md#outcome) | Short taps start 8 dB stronger | How it feels |

[Rotation](../worklist.md) needs no kernel change; its check is in the same sitting.

## Source

Branch `river-testX14`, worktree `build/riverX14/linux`, on riverX12's `91c551eeacd7`:

| Commit | Content |
| --- | --- |
| `3d4e0cb84536`, `cc41ff0c6b2e` | riverX09's plug detection. One conflict, in a comment. Its interrupt fix is already in riverX12 |
| `19724a24d3c7`, `ac41a6ae93f9` | riverX10's vibration option; the driver file is identical to riverX10's |
| `372bf99ac0a7` | Proximity: `vled-supply` in the device tree; the driver asks for 3.0 V at probe and holds it until removal |

The proximity commit is new and small: riverX08's test parameters and its `proximity_detail` file are left out. The
chip gets the same register writes as on riverX12. If the supply is missing, the sensor does not come up at all, light included.
`aw8691_drive` stays 0 at boot. The feel check sets 2 (8.75 V start) for its strong
taps, and before the example for one 40 ms tap and one 250 ms pulse to read the chip's registers, as in riverX10's record.
After each it is set back to 0.

### Volume caps

Identical to riverX12's, all 39 lines:

```sh
cd build/riverX14/linux
caps() { git show "$1:sound/soc/qcom/river-madera.c" | grep -E 'VOL_MAX|_PGA_MAX|_DIG_MAX|limit_volume|cap_sx|COMPONENTS|river-.*cap'; }
diff <(caps 91c551eeacd7) <(caps 372bf99ac0a7) && echo identical
```

`river_cap_sx_volume()` and `river_amp_late_probe()` are identical too (host test).

## Build

`build/riverX14/build.sh` has riverX12's options, `pack-acceptance.sh` packs the test image like riverX12's. Compared with riverX12:

- Configuration: the release name only. Device tree: one added line, `vled-supply`.
- Modules: the same 860 names, and the same 182 in the image. Code and data differ only in `tmd3702.ko`, `aw8695.ko` and
  `snd-soc-river-madera.ko`.
- The same three compiler warnings, all in the old PMI8950 charger driver, which River does not use.

| File under `build/riverX14/` | Bytes | SHA-256 |
| --- | --- | --- |
| `out/accept/ramboot-7.1.3-riverX14-g372bf99ac0a7.img`, test image, modules in memory | 33128448 | `de02d2402a0bc20f4807faec651fbef3d1df39104c1358b792b351a01a32c801` |
| `out/accept/modules.sha256`, its 182 modules | | `13a7a14760f93404cf6ac9b887636ca743c8b718023a9e9fcc3a78b19398118e` |
| `out/img/ramboot-7.1.3-riverX14-g372bf99ac0a7.img`, needs installed modules, not used here | 28495872 | `0985a54edc0f78d0170f62c25e35cb4a7b8b6b5810d01b5436c13a1e496058b5` |
| `out/modules-7.1.3-riverX14-g372bf99ac0a7.tar` | 61962240 | `eaaa93084b11f71c217039aaf1f5fb6db8933edc01de3e4d2456349119c6fd5f` |
| `out/build/.config` | | `01c69febaf7df208d2512679b146e40b219920464a42cb7d28834e56e27b987a` |
| `out/build/arch/arm64/boot/dts/qcom/sdm632-motorola-river.dtb` | | `d8202942c956c3c7d14ee95bbd02ffc1d03605b90548eea0657f6a1a99235611` |
| `SHA256SUMS`, the scripts of this kit and the reused ones | | `d51b0c7fc9c8f7781ef04eb138aa6fa06eaffbb4966d693477a78c7a45713b98` |

Before they contact the phone, both scripts check the test image, its module list, the lk2nd loader, every script in
`SHA256SUMS`, and `SHA256SUMS` itself against this table. The way back checks the scripts only. The other four files are not
used in this test and not checked. After an edit of a script: `build/riverX14/sums.sh`, then its new sum goes in this table.

## Hands-free part

About 7 minutes, silent in the room. Phone on USB with riverX12 running, 3.5 mm cable from its jack to the PC's line-in.
The PC's audio services must run, also for the rehearsal: without the line-in both scripts refuse before they contact the phone.
`--check` says so if they are stopped.

```sh
build/riverX14/acceptance.sh --check    # PC only
build/riverX14/acceptance.sh --stay     # leaves riverX14 running if everything passed
```

1. One RAM boot. riverX12's boot checks: release, services, modules, no charger driver, touch bound, sound, Wi-Fi, modem.
2. Sensors as on riverX12. L10 on at 3.0 V with a user, 20 proximity readings (recorded, the pose is unknown), vibration option 0.
3. Plug: control and `SW_HEADPHONE_INSERT` read 1, two interrupts, no storm, clamp and enable registers as stock.
4. Caps: the kernel refuses one step above each output cap, with nothing playing.
5. One 60 s sleep with the clock's alarm, then steps 2 and 3 again.
6. A 997 Hz tone at -20 dBFS into the cable, sink at 80 % and at 100 %, with the raw volume at or below its cap of 120. The PC
   records it. Pass: 80 % within 3 dB of -42.8 dBFS (riverX09's value), both sides equal within 1 dB, 100 % louder by 3 to 15 dB.
7. Without `--stay`, or after any failure: back to riverX12, and its stay-awake helper is started again if it ran before.

It refuses to start while another phone run is active on the PC, while a charger module is loaded, or below the
[battery rule](README.md#battery-rule-since-2026-12-12).

## Hands-on part

First a rehearsal without anybody, about 5 minutes; it makes about 30 short vibrations and no sound:

```sh
build/riverX14/hands.sh rehearse
```

Then one sitting of about 5 minutes. A window shows each step; the PC speaks it after one chime:

```sh
build/riverX14/hands.sh sitting
build/riverX14/hands.sh back        # afterwards
```

| Part | By hand | Pass, from the files |
| --- | --- | --- |
| Plug, quiet tone in the cable | Out, in, out, in | Switch and control agree with the tone at the line-in in all 4 moves, within 1 s |
| Plug, nothing playing | Out, in, out, in | Switch and control follow all 4 cues; the sound card is closed |
| Proximity | Hands away, cover the top edge, hand at 3 cm, away | Covered reads at least 1.25 times the free value and 20 counts more; the free value comes back within 15 % |
| Vibration | Phone in one hand, 4 pairs of 3 taps; answer with the volume keys: up = first was stronger, down = second | 4 of 4 right, no rattle; the chip's registers show 8.75 V at the start and 6.25 V later |
| Rotation | Swipe the lock screen away, quarter turn left, upright, right, upright | The display follows each turn. The rotation lock is off meanwhile and is put back |

The near level is computed as the geometric middle between the highest free reading and the lowest one with the hand at 3 cm,
or with the sensor covered if 3 cm is too weak. The installed level of 150 is compared with it. That iio-sensor-proxy switches
10 % above and below its level is assumed, not checked. Changing the installed level is a separate step.

One part alone: `build/riverX14/hands.sh go prox`.

## Limits and stop rules

- L10 only at 3.0 V, inside its unchanged 2.8-3.0 V limits. Vibration values 0 and 2 only. Headphone volume at or below the caps.
- No loudspeaker sound from the phone, no GPIO or pin read, no I2C scan, no charger driver, nothing installed or flashed.
- Stops: V_est below 3.75 V in the checks on the phone, below 3.70 V before a part, battery above 42 °C, a failed boot, a slot
  other than a, more than 100 jack interrupts in 5 s, a control above its cap, a fault of the vibration chip.
- By hand: Ctrl+C in the terminal stops the running part of `hands.sh`, puts its settings back, ends the
  recording and says "Stopped" after three chimes. A Ctrl+C in `acceptance.sh` leaves the phone as it is.

## Way back

Any restart returns to riverX12. If the restart stops in Motorola's fastboot, the scripts send one `fastboot reboot`. A kernel crash
restarts by itself after up to 2 minutes. A silent hang needs Power held 10-15 s.

## Host tests, 2026-12-24

`python3 tests/river-x14/test_x14.py`: 28 of 28. They cover the real proximity driver on a simulated chip and supply, the caps, the
phone rounds under BusyBox (some also under dash) with made-up phone commands, the verdicts on made-up and earlier recordings, and
both PC scripts against stand-ins for `ssh` and `fastboot`, with failures at the boot, jack, caps and tone steps, the way back, and Ctrl+C.

Not tested: anything on the phone, the window, and `rotation.sh` as a whole; it is the round of 2026-12-18 with longer poses.

## Approval

RAM boot, checks and sitting are covered by the [standing authorization](README.md). Moving any of the three parts into the
daily kernel, or changing the near level, needs its own yes and record.

## Outcome

Hands-free acceptance passed on 2026-12-24, all 11 stages: boot, sensors, plug seen as inserted before and after a 60 s sleep, caps,
the proximity supply at 3.0 V, both tones in the line-in recording (-43 dBFS at 80 %, -31 dBFS at 100 %), no new kernel warning, and
the return to riverX12. A first run the same day failed only in the kit's own check: both PMICs have a regulator named l10, and it
expected one. The check now takes the PM8953's; the kernel and the image did not change.

The sitting passed the same day, after a second acceptance (all stages) and a clean rehearsal:

| Part | Result |
| --- | --- |
| Plug, quiet tone in the cable | 4 of 4 moves; switch and control follow the tone by 0.16 to 0.22 s |
| Plug, nothing playing | 4 of 4 moves, 4 interrupts |
| Vibration | The stronger group named in 4 of 4 pairs, no rattle. Alexander wants the strong start every day |
| Rotation | Every turn followed, 3 to 7.5 s after the cue, the hand's own time included. Left gives transform 3, right 1 |
| Proximity, first round | The kit said pass, but the "covered" readings were the same as free (235); the hand was seen only from 11 s after that cue. Not accepted |
| Proximity, repeated | Free 234 to 242, covered 912 to 1307, hand at 3 cm 1197 to 1452, free again 236 to 242 |

**The installed near level of 150 does not fit this kernel:** the free reading of about 240 is above it, so the sensor would always say "near". A level
of about 500 fits both rounds (the kit computed 463 and 538). It must change together with the kernel, not before.

Two gaps in the kit: `judge.py prox` accepts a round in which only the hand at 3 cm was seen, and the open window keeps the kit's lock after the round.
In the repeated round the hand did not touch the glass (his word). **A hand or ear right on the glass is not tested**; in the first round
that may be what read as free. Face down on the desk gave 780 on [riverX08](riverX08.md#outcome), which speaks against it. To check on the next kernel with this supply.
