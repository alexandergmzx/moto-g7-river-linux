# Approval sheet: river9b (audio restart fixes)

Rule: [README.md](README.md) and the lab's safety rules. This sheet covers only what is listed here.

## 1. The kernel

| | |
| --- | --- |
| Release | `7.1.3-river9b-g9a21a099a50e` |
| Boot image | `artifacts/river/river9b/ramboot-7.1.3-river9b-g9a21a099a50e.img`, SHA-256 `405f0225d22383011653c5e0a2ea240bd57c4e584db0c11aec20f75b592a48d2` |
| Module archive | `artifacts/river/river9b/modules-7.1.3-river9b-g9a21a099a50e.tar`, SHA-256 `1ba46819c3331415d510544744cde86a2ff0c2e75d31a375f524b69f384ab90c` |
| Branch | `river-test9b` = river9 + 2 commits ([patches](../../../src/patches/river-test9b/)) |
| Command line | same blacklist as river9: nothing new loads at boot |

## 2. What is new, and the review

Two fixes for the two faults river9 showed:

1. **The hang** (one `aplay` call with several files: 7445 "Error queuing playback buffer -11",
   stuck in PREPARED). `q6asm-dai` kept its buffer position (`queue_ptr`) when a stream was
   prepared again, so the queue arithmetic wrapped. The fix resets the positions in prepare.
2. **The start click** (once in 9 starts, river9 replay 2). The Madera SLIMbus glue now turns on
   the SLIMbus channels in the DAI's prepare instead of its trigger. A candidate fix: 20 clean
   starts make it likely, not certain.

Code review: "safe to try with plan". Test-plan review: three blockers, all fixed in section 4
below (volume set and read back first; a timeout on every play; criteria a script can check).

## 3. Allowed actions (only these)

1. Copy the module archive to `/tmp`, check its SHA-256 against `artifacts/SHA256SUMS`, unpack it
   to `/usr/lib/modules/7.1.3-river9b-g9a21a099a50e/` (a new folder; refused if it exists), delete
   the archive. Copy the two test tones (`artifacts/river/river9/sine997_-20dBFS_48k_s16_{5s,2s}.wav`)
   to `/tmp` after the boot.
2. Boot this kernel by the hands-free route (`reboot bootloader`, `fastboot boot` of the
   force-fastboot lk2nd, `fastboot boot` of the image above after checking its SHA-256).
3. Stop the PipeWire, WirePlumber and feedbackd user services for this boot.
4. `modprobe` by name, in river9's order: `irq_madera`, `pinctrl_madera`, `madera_spi` (then hold
   the codec awake: `echo on > /sys/bus/spi/devices/spi0.0/power/control`); `slimbus`,
   `slim-qcom-ngd-ctrl`; `qcom_q6v5_pas`; `snd_soc_madera_slimbus`, `snd_soc_cs47l35`,
   `snd_soc_river_madera`. Dynamic debug for these modules only.
5. `amixer` on the river card, only these controls and values: `HPOUT1 Digital Volume` 96,96 or
   48,48 (never above 96 in this sheet); `HPOUT1L/R Input 1 Volume` 32; `HPOUT1L/R Input 1`
   SLIMRX1/SLIMRX2; `HPOUT1 Digital Switch` on/off; `SLIMBUS_0_RX Audio Mixer MultiMedia1` on.
6. `aplay` of the two test tones to `hw:$C,0`, each call wrapped in `timeout -k`; a background
   `dmesg -w > /tmp/d-live.txt`; copying logs back to the desktop.
7. On the PC: `scripts/pc-linein-record.sh` recordings, `scripts/tone-segments.py` and
   `scripts/wavcheck.py` analyses.
8. Reads: dmesg, `/proc/interrupts`, `/proc/asound`, battery voltage, uptime.
9. Reboot to Nura's own kernel at the end, or at any stop; then `scripts/river-apply-fixes.sh --check`.

The earbuds are never involved. The phone's jack stays cabled to the PC line-in (blue).

## 4. The session

`$C` is set inside every SSH call: `C=$(awk '/rivercs47l35/{print $1; exit}' /proc/asound/cards)`.
Every PC recording starts first, in the background; the phone command starts 1 s later.

| # | Step | Pass (judged by script output, not by ear) |
| --- | --- | --- |
| 1 | Boot, `uname -r`, cmdline blacklist, battery | release matches; battery at least 3.6 V |
| 2 | Module loads as in 3.4; start `dmesg -w > /tmp/d-live.txt` | "CS47L35 silicon revision"; "laddr 0x8a"; card `rivercs47l35` listed |
| 3 | **First mixer command:** `HPOUT1 Digital Volume` 96,96, then read it back with `cget` | read-back shows 96,96; **otherwise stop before any routing** |
| 4 | Routing (3.5); note `grep -c 'Error queuing' dmesg` (expect 0) and the GPIO 46 count | |
| 5 | PC: `pc-linein-record.sh --check`; then 5 s baseline `base.wav` with nothing playing | the check passes |
| 6 | Multi-file (the hang): 14 s recording; `timeout -k 3 15 aplay -D hw:$C,0` with the 2 s tone four times; rc | rc 0 (124 = hang: stop); `-11` count still 0; `tone-segments.py multi.wav --baseline base.wav --expect-level -43.6 --expect-total 7.5` PASS |
| 7 | Multi-file, long: 15 s recording; `timeout -k 3 16 aplay` with the 5 s tone twice | rc 0; `-11` count 0; `--expect-level -43.6 --expect-total 9.5` PASS |
| 8 | Restart loop at raw 96: 60 s recording; 20 × (`timeout -k 2 6 aplay -q` the 2 s tone; `sleep 0.5`), stop at the first non-zero rc | 20 × rc 0; `-11` count 0; `--expect-count 20 --expect-level -43.6` PASS (no CLICK, no LEVEL flag) |
| 9 | Volume 48,48 and read back; restart loop at raw 48: 32 s recording, 10 starts as in step 8 | 10 × rc 0; `--expect-count 10 --expect-level -67.7` PASS (clicks show best at this quiet level) |
| 10 | `dmesg` saved, GPIO 46 / NGD / BAM counts, battery | no `slim_stream`, `TX timed out`, q6asm or q6afe error; GPIO 46 unchanged |
| 11 | Reboot to Nura's kernel; `river-apply-fixes.sh --check` | four fixes present |

`tone-segments.py` checks, per channel: segment count, each segment's 997 Hz band level within
1 dB of the value given (river9 measured -43.6 at raw 96 and -67.7 at raw 48 with this script),
total tone time, no clipped sample, and no start or stop edge more than 6 dB over the baseline's
largest 3 kHz high-passed peak (river9's click read +8.3 dB; normal starts read at most +3.2 dB).

## 5. Not covered (a fresh yes each time)

Any volume above 96, the earpiece, the speaker, the microphones, suspend in this boot, any
`alsactl store`, any other module, any installed file change.

## 6. Stop conditions (stop, reboot to Nura's kernel if possible, report)

- Any `-11` line, any rc 124 or 137 (hang), any non-zero `aplay` rc.
- A failed pass criterion above (a CLICK flag included): no retry with other settings.
- A volume read-back other than the value just set.
- An unexpected reset or hang; any Oops, BUG, SError, external abort; an interrupt count climbing
  with nothing playing.
- Battery below 3.6 V at rest.

## 7. Way back

Any reboot returns to Nura's kernel (RAM boot; nothing installed changes except the module
folder). Undo it: `sudo rm -r /usr/lib/modules/7.1.3-river9b-g9a21a099a50e`.

## 8. Approval

Approved by Alexander on 2026-12-11 in chat: "yes, I approve" (river9b, river17b and river18 were offered together).

## 9. Run 1 and a proposed amendment (not approved yet)

Run 1 (2026-12-11) stopped at step 8: all 20 plays returned rc 0 with no `-11`, but
the 60 s recording held only 17 starts (a cycle takes 3.3 s, not 2.5 s). Log:
[2026-12-11-river9b-audio.txt](../logs/2026-12-11-river9b-audio.txt).

Proposed for run 2, only with a fresh yes: boot again as in section 3, set and read back the
volume and routing (steps 2-5), then step 8 with a 75 s recording and step 9 with a 40 s
recording; everything else unchanged.

Run 2 approved by Alexander on 2026-12-11 in chat: "yes, rerun and continue with the others".
