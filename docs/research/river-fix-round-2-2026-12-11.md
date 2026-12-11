# River fix round 2 (2026-12-11): river9b, river17b, river18

Desktop work only; nothing here ran on the phone. Kernels, modules and boot images are under
`artifacts/river/river{9b,17b,18}/` (sums in `artifacts/SHA256SUMS`), patches under
`src/patches/river-test{9b,17b,18}/`, approval sheets under `devices/river/approvals/`.
All builds: `scripts/river-build-test-kernel.sh`, exit 0, only the three known warnings
(`qcom-smbchg.c:1126`, `pmic-sec-write.c:30` and `:64`).

## river9b: the two audio faults of river9

**Fault 1, the hang** (one `aplay` call with four files: 7445 "Error queuing playback buffer
-11", stream stuck in PREPARED).

- `q6asm_dai_ack` (`sound/soc/qcom/qdsp6/q6asm-dai.c:318-330`) sends
  `(appl_ptr - queue_ptr) / period_size` periods. `queue_ptr` is zeroed only when the stream
  is opened and only grows after that.
- A second prepare in the same open stream resets the ALSA pointers (`pcm_lib.c:1769-1775`,
  `pcm_native.c:2003`), but `q6asm_dai_prepare` leaves `queue_ptr` at the old total. The
  unsigned difference wraps (about 176 million periods with aplay's default sizes); the write
  loop fills the SMD FIFO until `-EAGAIN`; ALSA rolls `appl_ptr` back; aplay retries forever.
- The same bug was fixed upstream only in the sibling `q6apm-dai` (`cab45ab95ce7`). No
  `q6asm-dai` fix exists in the clone's history; the bug looks present since `e386c2cf3df2`.
- Fix `e2015c3e228c`: reset `queue_ptr` in prepare, and the queue's `dsp_buf` and `hw_ptr` when
  a buffer is mapped again.
- The Madera SLIMbus glue is not at fault (checked against `soc-pcm.c` DPCM states and
  `drivers/slimbus/stream.c`).

**Fault 2, the start click** (once in 9 starts). Likely cause, not proven: the codec's SLIMbus
channels were switched on last, in trigger, after HPOUT1 was powered and the ADSP was already
sending. Fix candidate `9a21a099a50e`: enable them in the DAI's prepare. If the click stays:
the HP analog enable in madera's HP event, a slower output ramp (register 0x409), or a digital
mute held until trigger.

Open: a late WRITE_DONE from the old DSP stream after the remap could set `hw_ptr` to a stale
period (not checked whether CMD_CLOSE returns every buffer first).

Reviews: code "safe to try with plan". Test plan "needs fixes first", three blockers, all fixed
in [river9b.md](../../devices/river/approvals/river9b.md):
1. the boot default `HPOUT1 Digital Volume` 128 is above the 120 ceiling: set 96 first and read
   it back before any routing;
2. every `aplay` under `timeout -k`, `-11` counted after each step, `dmesg -w` to `/tmp`;
3. criteria a script can judge: new [`scripts/tone-segments.py`](../../scripts/tone-segments.py)
   (segment count, 997 Hz band level, total tone time, edge clicks on a 3 kHz high-pass).

Calibration of `tone-segments.py` on river9's recordings: band level -43.6 dBFS at raw 96,
-67.7 at raw 48; the river9 click reads +8.3 dB over the baseline's largest high-passed peak,
ten clean starts read -1.2 to +3.2 dB, so the limit is +6 dB. The reviewer's other point, clicks
show less at raw 96, is met by a second loop at raw 48.

## river17b: main camera OV12A10

Two blockers from the river17 review:

1. **CAMSS never finished setup.** CAMSS adds one async connection per endpoint
   (`camss.c:4429-4442`) and links sensors only once all have bound (`camss.c:4758-4795`).
   river17 still described the front camera, which was blacklisted. Fix `b7a7f6724ac1`: drop the
   front camera's port, node, GPIO 50 VANA switch and pin states from this dtb. The dtb compare
   (phandles masked) shows only removals.
2. **Set-format deadlock.** The v5 driver makes its own mutex the subdev state lock
   (`ov12a10.c:710`), and the core holds it when calling `.set_fmt`
   (`v4l2-subdev.c:1149-1176`); `ov12a10_set_format` locked it again. Fix `44c382528e33`: drop
   the inner lock. `set_stream` still locks on its own, unnested.

Carried over, untested: GPIO 47/35 active-high; S4 left out; chip ID read at 0x300a expecting
0x5612 (inferred from the vendor ID 0x1241 at 0x300b); 720p timing and rotation 270.
Built from the repo's base config plus the camera modules (river17 used river13's hand config).
Review: "safe to try with plan".

## river18: LSM6DSM over spi-gpio

Rebuilt from scratch (the first build was killed by the desktop reboot). The planned blacklist
missed `st_lsm6dsx_i2c`, whose OF table also matches `st,lsm6dsm`: udev would have autoloaded
it with `st_lsm6dsx` once the SPI device appeared (no bus traffic, but the plan's checks and
unload would fail). Now blacklisted. No source change; the dtb is byte-identical to the
reviewed one. Branch base `a49892903fcf` (river15's parent; the river15 hog commit is left out,
as spi-gpio claims the pins itself).

Open: MOSI 20 / MISO 21 roles rest on the downstream convention; the IMU's I/O supply under Linux
is unknown; INT1 (GPIO 42) left unconfigured; unloading spi-gpio leaves the pins driven until a
reset; `dtbs_check` not run (dt-schema not installed). Review: "safe to try with plan".
