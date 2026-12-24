# riverX16 from RAM: does the phone take a call's sound path?

riverX16 is [riverX15](riverX15-daily.md) plus call audio. This record asks for part A: start it once from RAM, test the sound path **without a call and
without a SIM**, go back to riverX15. Part B, the first real calls, is written down below but is not asked for here.

## What it changes on the phone

**Nothing is installed, flashed or erased.** The image carries its own 183 modules in memory; the next restart starts riverX15 from the disk as before.
The test's files are in `/tmp`, which is memory. Like any start, the running system writes its usual files to the disk: its journal, the clock, and the
sound card's levels at shutdown. The test puts levels and routes back before that. After a crash they are not saved at all.

| File under `build/riverX16-voice/` | SHA-256 |
| --- | --- |
| `out/accept/ramboot-7.1.3-riverX16.img`, the reviewed test image | `318d2bca88e430dc2030ef8fa508218bb9682ff308742a01a8a5dc62ee167e5f` |
| `SHA256SUMS`, the image, the kernel files, the scripts and the reused ones | `e449f483f64d2d23b23cde952b3e9f8cb1c953c1bf5f873a9f5c6dd5b79c0b4b` |

After an edit of a script: `sums.sh`, then the new sum of the list goes in here. The image keeps its sum.

## Commands

| Command | What |
| --- | --- |
| `build/riverX16-voice/run.sh check` | PC only: what is still missing |
| `build/riverX16-voice/run.sh run` | Part A, hands-free, about 7 minutes |
| `build/riverX16-voice/run.sh home` | Only the way back, from any state. Needs no approval |

`run` refuses without contacting the phone unless this record is approved and names both sums, every sum is right, and a root filesystem backup at
most 3 days old passes its check. It refuses with nothing changed unless riverX15 runs, no other test uses the phone, the battery check for writes
passes, no charger module is loaded, and charge enable (`0x1042`) reads 00.

**Automatic charging must be off first,** if it is installed: `build/riverX15-charging/charging.sh off`. It stays off afterwards, also on riverX15, until
`sudo river-charging on` on the phone. The script says so at the end.

## What is tested

1. **The start:** release; the 183 modules; no charger driver and charge enable 00; no failed service; touch, Wi-Fi, sound card; speaker ceilings 817 and 8,
   in the kernel log and at the controls; no kernel warning except the known display clock one.
2. **The voice path** (`phone/voice-nosim.sh`, about 2 minutes): the audio processor accepts the path as built; ten times in a row; music starts and stops during it
   and still plays afterwards; the installed call helper q6voiced opens and closes it on a made-up call signal. If the path is refused, two other forms are tried once.
3. **After it:** charge enable 00, services, kernel log again.
4. **riverX15 again:** release, no charger driver, charge enable 00, no failed service, and the stay-awake helper runs if it ran before.

**No sound:** every stream is silence. Opening the path powers the chosen output, and the sound profile keeps the loudspeaker amplifier at its ceiling, so the
test first sets the loudspeaker and the earpiece to their lowest level, reads that back, and refuses to go on otherwise. Headphone level is not changed:
nobody should wear headphones on the phone's jack meanwhile. The microphone path is opened; nothing is recorded or sent.

## Limits and stop rules

- Never a restart while an armed charger module is loaded. riverX16 has the module on its block list, and nothing loads it.
- It goes home at once, without the voice test, if the release, the charger, charge enable, the sound card or a speaker ceiling is not as expected
  or could not be read,
  below 3.75 V estimated, above 42 °C, or if the slot is not a.
- Every wait has a limit: 7 minutes for the checks, 7 for the voice test, 15 for the way home. The proof on riverX15 comes on top of the 15: normally
  under a minute, at worst three rounds of copying the check files, each followed by a check of at most 4 minutes.
- No other phone run beside it: it takes the lock of the charging kits.

## Way back

- **Always, also after a failure, a lost link or Ctrl+C,** the script goes home and proves it. A phone that stops in fastboot gets one `fastboot reboot`,
  and a second one only if it stops there again.
- **A kernel crash** restarts the phone by itself into riverX15; the script notices and saves the kernel's last lines.
- **If the PC or the cable goes away once the phone's own timer is set,** the phone restarts by itself 25 minutes after that. It may then wait in fastboot
  for `run.sh home`.
- **Before that timer is set, nothing restarts the phone by itself.** The script sets it about 20 s after riverX16 first answers. If the PC dies earlier, or
  riverX16 starts without a working USB network, the phone stays in fastboot or on riverX16: it needs `run.sh home`, or hands on the Power key.
- **Result 4** means the way home is not proven, also when charge enable could not be read on riverX15: pull the cable if in doubt, then `run.sh home`. If nothing answers: hold Power 10-15 s until the screen goes dark, then press it. Never
  both volume keys. Hands are needed after a silent hang, and when riverX16 has no USB network.

## What stays unknown until a real call

Whether the other side is heard and hears us; whether the voice comes on both channels; loudness, echo and noise (there is no calibration yet); whether the
modem starts the voice stream with this setup; switching between outputs in a call; how a call ends. A pass here means only that the audio processor takes the path.

## Host tests, 2026-12-24

`tests/river-x16-voice/run.sh`: all passed, with a made-up phone, in a namespace without network, USB devices or sound.

| Suite | Checks | What |
| --- | --- | --- |
| `check` | 97 | The phone checks with the real helpers of riverX12 and riverX15 and 28 single faults; the voice test's own nine tests |
| `shell` | 13 | The commands as the phone's shell gets them, and what is read as "free" or "charging" |
| `gates` | 37 | Missing or wrong record, sums, image, backup; phone busy, charging, low |
| `runs` | 151 | A whole run; 24 disturbances that still end on riverX15; 10 that say "not home", then `home` |
| `homes` | 31 | `home` from seven states, and from an old start that is just going down |
| `signals` | 76 | Ctrl+C, TERM and a closed terminal at six moments; the script killed, then `home` |

Not tested: anything on the phone.

## Approval

Approval: approved by Alexander on 2026-12-24, part A only: one start of riverX16 from RAM after its review, with nothing installed. Part B needs its own yes.

## Outcome of part A

**Passed on 2026-12-24, at the first try, in 3.5 minutes.** The audio processor takes the voice path.

- riverX16 started from RAM with every check passed: no charger driver, charge enable 00, speaker ceilings 817 and 8, no new kernel warning.
- The path opened as built (V3 session, ports `0x4001` and `0x4000`) 11 of 11 times. No other form was needed.
- Music started and stopped during it, played afterwards, and did not take the path's channels away.
- The installed call helper q6voiced opened and closed it on a made-up call signal.
- Levels and routes were put back; the phone went back to riverX15 by an ordinary restart, charge enable 00.

Open: everything in "What stays unknown until a real call".

## Part B, later: the first real calls

**Not part of this approval, and not ready:** `run.sh` has no mode that stays on riverX16. That needs a passed part A, a small tool, a SIM with credit, and its own yes.
At the desk, or outdoors if the signal is weak. A quiet profile (`ucm/HiFi-calltest.conf`) lies over the installed one in memory, so the
loudspeaker starts 38 dB below its ceiling.

| Step | Hands |
| --- | --- |
| 1. Put the SIM in with the phone off, start riverX15, enter the SIM's PIN | **Yes** |
| 2. Start riverX16 from RAM, put the profile in place, check signal and levels, **check that nothing is recording** | PIN once more |
| 3. Earpiece: choose it, call, listen and speak, hang up | **Yes** |
| 4. Headset, sound only: the phone's own microphone is used, a headset's is not supported yet. Start low, plug in, then put it on | **Yes** |
| 5. Loudspeaker, last: choose it, `speaker-call.sh low` **before** the call, phone away from the ear, then `up` step by step. The volume slider does not reach it | **Yes** |
| 6. Copy the logs, go home to riverX15 | No |

- **No recording may run when a call starts:** it keeps the microphone port at two channels while the call expects one.
- Choosing Loudspeaker again sets its start level again. Never above the kernel's ceilings, 817 and 8.
- Stop: howling or a loud noise (hang up), a kernel warning, a hot phone, V_est below 3.75 V. No number, message or voice goes into the logs or this record.
