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

## river17c

River17b on the phone (2026-12-11): sensor bound, graph linked, formats set, then STREAMON gave
EBUSY with `gcc_camss_csi1phytimer_clk status stuck at 'off'` from `camss_enable_clocks` in
`csiphy_set_power` ([log](../../devices/river/logs/2026-12-11-river17b-main-camera.txt)).

Analysis (desktop only; three independent analyses, one hypothesis each, every finding re-checked
in a second review, then a synthesis):

- **Most likely cause (all three agree after cross-check):** the 100 MHz entry of
  `ftbl_csi_phytimer_clk_src` (`gcc-msm8953.c:966-971`) selects `P_GPLL0_DIV2`, which the
  `gcc_xo_gpll0_gpll0div2_2_map` (`:229-233`) puts on mux input 2. Downstream msm8953
  (`clock-gcc-titanium.c:1231-1291`, `msm-clocks-hwio-titanium.h:485-486`) uses input 4 for
  GPLL0_DIV2 on these RCGs. CAMSS picks 100 MHz because the OV12A10's fixed 216 MHz link needs
  only 56.7 MHz (`camss.c:32-33`, `camss-csiphy.c:159-187`); the phone read 99,999,975 Hz.
  The tissot v5 series (patch 1/7, Hikmah Gumelar) reports the same "stuck at off" on the Mi A1
  with the same sensor on CSIPHY0 and changes the entry to `F(100000000, P_GPLL0, 8, 0, 0)`,
  tested on hardware; msm8939 already does this (`gcc-msm8939.c:1149-1153`).
- **Ruled out:** dts clock wiring (`0x55` = `GCC_CAMSS_CSI1PHYTIMER_CLK`), register offsets
  (match downstream), enable order and AHB dependencies, a missing GPLL0 early-div vote,
  `CLK_IS_CRITICAL`. The "sync_state() pending" line only delays disabling unused clocks.
- **Possible, secondary:** no VFE GDSC is voted when the CSIPHY powers up (`camss.c:4841-4842`,
  `camss-vfe.c:892-906`, pipeline walk order `v4l2-mc.c:525-529`), but nothing places the PHY
  timer inside a VFE GDSC. Next test only if river17c still fails: vote the VFE0 domain before
  `camss_enable_clocks`.

River17c = river17b + tissot v5 patch 1/7 applied unchanged with `git am` (author kept),
nothing else. Not for upstream from here: the tissot series carries the fix.

## river19 / river19b: the IMU mount matrix

Measured (river18 runs 2-3): upright the chip reads +1 g on Y; flat, screen up, -1 g on Z.
By the kernel binding (`Documentation/devicetree/bindings/iio/mount-matrix.txt`: screen up
z = +g, top up y = +g) that is `"-1,0,0; 0,1,0; 0,0,-1"` (river19). The river19 review found that
iio-sensor-proxy, which Phosh uses, applies the matrix and then calls y > 0 bottom-up, x > 0
left-up and z > 0 face-up (`orientation.c`, checked in its source; no other inversion in
`accel-mount-matrix.c` or `drv-iio-poll-accel.c`), so river19 would turn Phosh 180 deg. River19b
uses `"1,0,0; 0,-1,0; 0,0,-1"` (det +1) for Phosh. Before any upstream dts, this conflict between
the binding text and iio-sensor-proxy needs Alexander's look at what other upstream phones do.
The sysfs file is `mount_matrix` (shared by all channels).

## river20: front and depth cameras with the clock fix

River16 + tissot v5 1/7; dtb identical to river16. Review (one reviewer per driver, each re-checked
in a second review): both "safe to try with plan".
- s5k4h7yx (front): no state_lock, each op takes the driver mutex once, controls use the `__`
  variants: no self-deadlock. One mode 3264x2448 SGRBG10. Advertised link 600 MHz, register table
  350 MHz (OP PLL 700 MHz, 4 lanes): settle count 11 instead of 12, may give no frame. Keeping
  600 MHz avoids the GPLL0_DIV2 entries of csi/vfe clocks (`gcc-msm8953.c:855-856, 1646-1647`).
  PHY timer 157.5 MHz minimum -> 200 MHz from GPLL0/4. Analogue gain default 0 (dark frame likely).
- s5k5e9 (depth): state_lock = control-handler lock, no private mutex: no deadlock. One mode
  2592x1944, 2 lanes, link 480 MHz advertised vs about 438 MHz in its table (settle 12 either way).
  Default gain 1024 (32x): set 64 before streaming.
- Both: CAMSS starts stages from the video node toward the sensor and does not unwind on a sensor
  start failure; no hung-task detector in this config, so timeouts and D-state checks by hand.
