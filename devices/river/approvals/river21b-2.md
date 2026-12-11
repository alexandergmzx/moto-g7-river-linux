# Approval sheet: river21b, second session (sound through PipeWire, cameras through libcamera)

Rule: [README.md](README.md) and the lab's safety rules. This sheet covers only what is listed here.
Kernel: the same river21b as [river21b.md](river21b.md) (`7.1.3-river21b-ge81dce618190`, boot image SHA-256
`fa36bde4bdb154ca4a4ce97598fde380ee3e27db3a77ac94cdc989de3c21adb5`, module folder already installed).

## 1. What is new

Not the kernel: the installed headphone UCM2 profile and `user` in group `video` (both
2026-12-11, [fixes](../fixes/README.md)). This session checks that PipeWire uses the profile
with the kernel's volume cap, and that libcamera sees and runs the three cameras as the user.
The phone's jack stays cabled to the PC line-in; earbuds are not involved.

## 2. Allowed actions (only these)

1. Boot river21b by the hands-free route (image SHA-256 checked).
2. Reads: `id` (group video), `wpctl status`, `wpctl inspect` of the river sink and device,
   `pactl list cards` (profile and `api.alsa.use-ucm`), `amixer cget` of the HPOUT1 controls,
   `/proc/asound`, dmesg, the PipeWire/WirePlumber journal; `alsaucm -c hw:0 list _verbs`.
3. **Sound through PipeWire**, as the user, PipeWire running normally:
   - only if the river sink uses the UCM profile (HiFi, use-ucm true) and `HPOUT1 Digital Volume`
     reports max 120: `wpctl set-default` to the river sink; `wpctl set-volume` to 0.5 then
     1.0 (1.0 = raw 120 at most, the kernel cap); at each, `timeout 15 pw-play` of the 5 s test tone
     while the PC records, then read back `HPOUT1 Digital Volume`;
   - `wpctl set-volume` 1.5 once (over-amplification) with a read-back only, no playback.
4. **Cameras through libcamera**, as the user (no sudo), PipeWire and WirePlumber stopped first:
   `timeout 20 cam -l`; per camera `timeout 20 cam -c N -p`; `timeout 30 cam -c N -C 30` (no file);
   one processed frame `timeout 40 cam -c N -s width=W,height=H,pixelformat=RGB888 -C 20 -F /tmp/cN.ppm`
   at a reduced size (main 1280x720, front 1632x1224, depth 1296x972); copy the frames back.
5. Reboot to Nura's own kernel at the end, or at any stop; then `scripts/river-apply-fixes.sh --check`.

## 3. Pass criteria

- Sound: PipeWire's river device uses the UCM profile (HiFi); playback at 0.5 and 1.0 is heard on the
  line-in as a clean 997 Hz tone; at 1.0 `HPOUT1 Digital Volume` reads at most 120 and the band
  level is at most river9's raw-120 level (-31.5 dBFS, +1 dB); at 1.5 the read-back stays at most 120.
- Cameras: `cam -l` lists three cameras as the user; 30 frames from each without error; one
  viewable RGB frame per camera; buffers come from udmabuf (as the user), not the CMA heap.

## 4. Not covered (a fresh yes each time)

The earbuds, speaker, earpiece, microphones; Snapshot or any app on the screen; installing or
changing any file or package; suspend; anything not listed above.

## 5. Stop conditions (stop, reboot to Nura's kernel if possible, report)

- The river sink not on the UCM profile, or `HPOUT1 Digital Volume` reporting a max above 120 or a
  value above 120 at any time: stop before (more) playback.
- A line-in level above the pass limit, clipping, any `-11`, a playback hang.
- A `cam` timeout, a D-state task lasting over 5 s (iio-sensor-proxy's polling reads excepted, see
  river21b run 2), a camera, IOMMU or memory-allocation error, a display or GPU failure.
- An ADSP crash; an unexpected reset; any Oops, BUG, WARN, SError (the known `pclk0` boot warning
  excepted); battery below 3.6 V at rest.

## 6. Way back

Any reboot returns to Nura's kernel. The profile and the group stay (undo in the fixes README).

## 7. Approval

Approved by Alexander on 2026-12-11 in chat: "yes, I approve river21b-2, run it".
