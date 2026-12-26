# riverX17 from RAM: does the loudspeaker's protection firmware run, in silence?

riverX17 is [riverX15](riverX15-daily.md) with the same settings, plus a module option of the sound card, `amp_fw`, off by default. With it on, the loudspeaker
amplifier may load Motorola's protection firmware into its own processor and is driven in the order of the phone's Android. This record asks for
**one start from RAM and one silent test**, then back to riverX15. Nothing here is louder: a first audible test needs a record of its own.

## What it changes on the phone

**Nothing is installed, flashed or erased.** The image carries its own 183 modules in memory; the next restart starts riverX15 from the disk as before.
The test's files are in `/tmp`, which is memory. Like any start, the running system writes its usual files to the disk: its journal, the clock, and the
sound card's levels at shutdown. The test puts levels and routes back before that.
Exception: if the link is lost for a minute, the restart may overtake it; then muted levels may be saved. Choosing the speaker in the sound settings sets them again.

The two firmware files come from this phone's own backup of Android's vendor partition, copied out read-only. They go to the phone's memory for this test.
They are not in the image, not in Git and not to be passed on.

| File under `build/riverX17/` | SHA-256 |
| --- | --- |
| `out/accept/ramboot-7.1.3-riverX17.img`, the test image | `8e86883b60544a0c2961c024dc7ce727a7eda09e03c0a8c39f2f1ba76a5d1968` |
| `SHA256SUMS`, the image, the kernel files, the firmware, the scripts and the reused ones | `26eadee32da9020d6ddb27292de66d548d64d08b168498152461ee200d6f0d3d` |
| `riverX17.patch`, all changes against riverX15's source | `de647ad5df00809babd2f5276780a625da76ab9bcfedb4736b8077da0fb9c2b3` |
| `firmware/cs35l41-dsp1-spk-prot.wmfw` | `901b340fbfdc141d45a3ffc05689961299c4baf539ba6cfa4c1233e10aeeefe8` |
| `firmware/cs35l41-dsp1-spk-prot.bin` | `c2042a4bea4bfdfa2937c01713502a9414025d4289886848989bf86b6e8631e5` |

After an edit of a script: `sums.sh`, then the new sum of the list goes in here. The image keeps its sum.

## What is different in the kernel

Four source files, all behind `amp_fw`. The option is read when the sound card's module loads and cannot be changed while it runs.

- **Off** (as it starts): the amplifier gets the same register accesses as on riverX15, in the same order. Shown on the PC, not on the phone.
- **On:** the firmware can load, only as version 400a4 v0.1.0 with algorithm cd v17.0.1 and only together with its `.bin` file. The amplifier is muted from the
  start and is unmuted only after the firmware has answered "running". It is muted again and told to pause before it is switched off.
- **If the firmware does not answer, answers wrongly, stops or reports a bus error:** muted, one line in the kernel log, and silent until the firmware is
  loaded again. If the mute cannot be read back, the amplifier is switched off instead.
- Its input 6 is `0x21` as in Android. This amplifier never hibernates with the firmware.
- One line per start and stop with the registers `4c00`, `2018`, `4c54` and `13004`.
- **The ceilings are riverX15's: analog 8 (8.5 dB), digital 817, the others the same.** No option raises them.
- **The amplifier's I2C bus stays at 100 kHz.** Its speed is one setting in the device tree for the whole bus, which the vibration motor shares, so it
  cannot follow the option.

## Commands

| Command | What |
| --- | --- |
| `build/riverX17/run.sh check` | PC only: what is still missing |
| `build/riverX17/run.sh silent` | Everything, hands-free, about 5 to 8 minutes (an estimate) |
| `build/riverX17/run.sh home` | Only the way back, from any state. Needs no approval |

`silent` refuses without contacting the phone unless this record stands in `devices/river/approvals/riverX17.md`, is approved and names both sums, every sum is right, and a root
filesystem backup at most 3 days old passes its check. It refuses with nothing changed unless riverX15 runs, no other test uses the phone, the battery
check for writes passes, no charger module is loaded, and charge enable (`0x1042`) reads 00.

**Automatic charging must be off first,** if it is installed: `build/riverX15-charging/charging.sh off`. riverX17 does not charge: the charger's module is
on its block list. Charging stays off afterwards, also on riverX15, until `sudo river-charging on` on the phone.

## What is tested

1. **The start:** release; the 183 modules; no charger driver and charge enable 00; no failed service; touch, Wi-Fi, sound card; speaker ceilings 817 and 8,
   in the kernel log and at the controls; `amp_fw` off; no kernel warning except the known display clock one.
2. **The option off:** one second of zeros on riverX15's way; no line of the new code.
3. **The firmware:** the sound card's module is loaded again with `amp_fw=1`. The pair loads from a folder in memory; the kernel log and the amplifier's processor must name exactly these
   two files and versions. The calibration that Android stored for this speaker is written: `0x26c9`, `0x1c`, `1`, `0x26ca`.
   If the log lacks the algorithm's line, the script notes it; the kernel starts no other version. Only the script's checksum tells which `.bin` it is, not the kernel.
4. **A first playback:** RESUME answered; processor state 2 and its heartbeat counts; algorithm state 0 and error 0; calibration accepted
   (status 2); the four registers as in Android.
   Three calibration values are read again from the running firmware. The ambient value and `CSPL_ENABLE` can only be read from the kernel's copy.
5. **20 more starts and stops,** each with the same checks and with PAUSE answered.
6. **The sound card's module once more** out and in: firmware, calibration and playback again.
7. **The player killed** in the middle: PAUSE answered, muted, and the next start is right.
8. **Everything off:** firmware unloaded, `amp_fw` off, levels and routes as found. Then charge enable 00, services and kernel log again.
9. **riverX15 again:** release, no charger driver, charge enable 00, no failed service, and the stay-awake helper runs if it ran before.

**No sound.** Only zeros are played. Before every start the speaker's analog gain reads 0 and its digital volume reads 0, which is mute, or the start does
not happen; both are read again during the playback. The digital volume sits behind the firmware, so it also mutes a test tone of the firmware itself.
Headphones and the codec's own speaker output are disconnected meanwhile.

PulseAudio is held off in memory until the restart, as in riverX11's speaker test: other programs have no sound during the run.

## Limits and stop rules

- Never a restart while an armed charger module is loaded.
- It goes home at once, without the silent test, if the release, the charger, charge enable, the sound card, a speaker ceiling or the option is not as expected or could
  not be read, below 3.75 V estimated, above 42 °C, or if the slot is not a.
- **The silent test stops at the first thing that is not as listed above:** another file, version, register or state; a missing answer; a heartbeat that stands
  still; a level that changed; any sound, I2C or amplifier error in the kernel log. Then it switches everything off, says so, and the phone goes home.
- **The temperature is written down and not judged.** While muted the firmware has no current to measure, so its value may mean nothing.
- Every wait has a limit: 7 minutes for the checks, 10 for the silent test, 15 for the way home. The proof on riverX15 comes on top.
- No other phone run beside it: it takes the lock of the charging kits.

## Way back

- **Always, also after a failure, a lost link or Ctrl+C,** the script goes home and proves it. A phone that stops in fastboot gets one `fastboot reboot`,
  and a second one only if it stops there again.
- **A kernel crash** restarts the phone by itself into riverX15; the script notices and saves the kernel's last lines.
- **If the PC or the cable goes away once the phone's own timer is set,** the phone restarts by itself 30 minutes after that. It may then wait in fastboot
  for `run.sh home`.
- **Before that timer is set, nothing restarts the phone by itself.** The script sets it about 20 s after riverX17 first answers. If the PC dies earlier, or
  riverX17 starts without a working USB network, it needs `run.sh home`, or hands on the Power key.
- **Result 4** means the way home is not proven: pull the cable if in doubt, then `run.sh home`. If nothing answers: hold Power 10-15 s until the screen goes
  dark, then press it. Never both volume keys.

## What this does not show

- **Whether the speaker is protected.** A pass means only that the firmware loads, accepts the calibration and answers. Whether its temperature and its limits
  are right needs sound. The ceilings must not go up on this record.
- **Whether a crash of the firmware is caught on the phone.** It cannot be provoked safely here. The kernel looks at the state, the heartbeat and three
  documented error registers every half second, which has only been tried on the PC. The watchdog's interrupt bit is taken from a sister chip's driver (CS35L45): no public document names
  it for this amplifier. If that bit is wrong, a crash is noticed up to half a second later.
- **How long the load takes on this phone.** About 5 seconds at 100 kHz by calculation. One block of 18 kB goes over the bus in one piece, which was never tried here; vibration
  has to wait meanwhile.
- **With the option on and the source set to "ASP", the sound goes past the firmware,** as on riverX15 and with the same ceilings. The start line says so.
- The firmware brings about 45 mixer controls of its own, some of which could switch it off. That does not matter with today's ceilings. It does before any higher one.
- Sleep of the phone with the firmware loaded, calls, and hours of playback.

## Host tests, 2026-12-26

`tests/river-x17/run.sh`: all passed, in a namespace without network, USB devices or sound.

| Suite | Checks | What |
| --- | --- | --- |
| `driver` | 16 tests | The amplifier code of riverX15 and riverX17, compiled for the PC, on a made-up amplifier: the same accesses with the option off; Android's order with it on; no unmuted output in any failure. 21 mistakes built in on purpose were all found |
| `silent` | 10 tests | The silent test on a made-up sound card: a right one passes, each of 29 single faults stops it, and everything is off afterwards |
| `check` | 102 | The phone checks with the real helpers of riverX12 and riverX15, and 30 single faults |
| `shell` | 13 | The commands as the phone's shell gets them, and what is read as "free" or "charging" |
| `gates` | 40 | Missing or wrong record, sums, image, firmware, backup; phone busy, charging, low |
| `runs` | 169 | A whole run; 28 disturbances that still end on riverX15; 10 that say "not home", then `home` |
| `homes` | 31 | `home` from seven states, and from an old start that is just going down |
| `signals` | 76 | Ctrl+C, TERM and a closed terminal at six moments; the script killed, then `home` |

These tests ran before the first start on the phone; its outcome is below.

## Approval

Approval: approved by Alexander on 2026-12-26 for `silent`: one start of riverX17 from memory for the silent test, volume limit unchanged. Nothing audible, nothing louder.

## Outcome

**2026-12-26: passed, 4.5 min with both restarts.** Nobody touched the phone.

| Part | Result |
| --- | --- |
| Option off | as riverX15: ceilings 817 and 8, muted, no firmware |
| Load | firmware 400a4 v0.1.0, algorithm cd v17.0.1 and its `.bin`, in 4.4 s at 100 kHz, twice |
| Calibration | accepted (status 2), also read back from the running firmware |
| Playback of zeros | processor state 2, heartbeat counting, error 0, registers as in Android, RESUME and PAUSE answered |
| 20 starts and stops, a reload of the card, the player killed | passed, muted at every end |
| Temperature | 23.0 °C, not judged: muted, the firmware cannot measure the coil |
| Afterwards | riverX15, no failed service, automatic charging on again |

**Not shown, as said above: that the speaker is protected.** Next would be sound through the firmware at the same ceilings, with a record of its own.
