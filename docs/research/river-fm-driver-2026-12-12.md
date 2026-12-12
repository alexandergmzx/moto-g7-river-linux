# River FM radio: a kernel V4L2 radio driver (research, 2026-12-12)

Desktop research only. Nothing here touched the phone and no code was written. Every fact carries
a citation; inferences are marked **(inference)**. This is the follow-up to
[river-fm-2026-12-12.md](river-fm-2026-12-12.md) (called "FM doc" below) and to the worklist item
"FM kernel radio driver" ([worklist.md:397](../../devices/river/worklist.md)).

## Sources and cite keys

- **K:** = mainline tree `src/linux-msm8953`, branch `river-test31` (7.1.3), read with
  `git show river-test31:<path>`. Line numbers are for that branch.
- **R / T / U** = downstream `radio-iris.c`, `radio-iris-transport.c`,
  `include/uapi/media/radio-iris.h` from LineageOS `android_kernel_motorola_sdm632` lineage-20,
  as in the FM doc's source list (FM doc:6-24).
- **io.cpp / comp.cpp / rds.c** = v4l-utils `utils/v4l2-compliance/v4l2-test-input-output.cpp`,
  `utils/v4l2-compliance/v4l2-compliance.cpp`, `lib/libv4l2rds/libv4l2rds.c`
  (https://git.linuxtv.org/v4l-utils.git).
- **vince** = Kostiantyn Andriiuk's postmarketos-xiaomi-vince repo
  (https://github.com/kotXio/postmarketos-xiaomi-vince), kernel patches under
  `packages/linux-postmarketos-qcom-msm8953-r16/kernel-series/`. "0035" etc. are patch numbers.
- **Riegel p1 / p2** = Damien Riegel's 2017 gists
  (https://gist.github.com/d-k-c/3d7aacb78f462b60011f1d753d526de7,
  https://gist.github.com/d-k-c/d2c0bef86811dcd92f15014abb334018).
- Logs: `devices/river/logs/2026-12-12-river30-fm.txt` (**fm30**),
  `2026-12-12-river31-radio-tool.txt` (**tool31**), `2026-12-12-river31-fm-live.txt` (**live31**).
- Scratch copies (not durable): `<SCRATCH>/` (`iris/`, `v4lu/`,
  `vince/`, `gist/`).

## 1. Summary

- **What.** A small kernel driver that turns the WCN3660B FM receiver into a standard V4L2 radio
  device, `/dev/radio0`. It speaks the same command protocol that `scripts/river-radio.py` speaks
  today, over the same SMD channel `APPS_FM`, but from inside the kernel.
- **Why.** With `/dev/radio0`, existing Linux tools and apps can tune, seek and read RDS:
  `v4l2-ctl`, `rds-ctl`, fmtools, xawtv `radio`, qv4l2. No river-specific app is needed.
- **Audio stays separate.** FM sound already reaches ALSA through the INT_FM_TX DSP port
  (src/patches/river-test31/0001-0004). The radio driver does not touch audio. Apps loop ALSA
  capture to playback, as river-radio does now.
- **Size.** Receive-only, one C file, about 800-1,100 lines with RDS **(estimate)**. A working
  receive-only driver without RDS already exists for another msm8953 phone: vince 0035 is 624
  lines of C plus a 172-line header. The worklist's 1,000-1,500 lines is probably high.
- **Prior art.** No Qualcomm WCNSS FM driver is in mainline or (as far as searches reached) on the
  lists. Two out-of-tree ports exist: Riegel 2017 (a 5,500-line copy of downstream) and vince 2026
  (small, modern, same chip as river). See §6.
- **Effort (estimate).** Prototype to a compliance-clean test module: roughly 4-6 working
  sessions plus 3-4 short phone runs under sheets. Upstreaming is a separate, longer decision.
- **Recommendation.**
  1. First, two cheap steps with no kernel code: a read-only check for an `APPS_FM` rpmsg device
     on a fresh boot, and one short userspace RDS capture (sheet) to settle the raw RDS format.
  2. Then write our own receive-only driver, shaped for upstream: si470x for the V4L2 side,
     btqcomsmd and wcn36xx for the transport, vince as the field-tested protocol reference.
     Open `APPS_FM` on the first open of `/dev/radio0` and close it on the last close, so
     river-radio.py still works when the radio node is idle.
  3. Build it in steps (power/tune -> seek -> RDS), each as a local test kernel module on its own
     approval sheet, and require a clean `v4l2-compliance` run before any upstream talk.

## 2. What exists today

- **Userspace tool.** `scripts/river-fm.py` (protocol, whitelist) and `scripts/river-radio.py`
  (daemon with tune, seek, status, stop) open `APPS_FM` through `rpmsg_ctrl`/`rpmsg_char`
  (scripts/river-fm.py:28, :76). First run passed on river31: start, tune, seek up and down,
  status, stop ([sheet](../../devices/river/approvals/river31-radio.md); tool31;
  [device.md:161](../../devices/river/device.md)). Guide: [fm-radio.md](../guides/fm-radio.md).
- **Proven protocol.** HCI-like frames, the command table, the receive sequence, band config and
  RSSI are in FM doc §3. The never-send list is FM doc §4. Results on the phone are FM doc §9.
  Facts the logs settled that the driver depends on:
  - The firmware offers `APPS_FM` on the pronto edge (fm30:7-8).
  - Each SMD packet holds exactly one event (fm30:37-105).
  - ENABLE_RECV (0x4C01) answers with an 18-byte Command Complete frame: event 0x0f, plen 0x10,
    ncmd, opcode LE16, status, then the 12-byte recv_conf (87.5-108 MHz, 75 us, 200 kHz)
    (fm30:37-39).
  - GET_STATION_PARAM (0x4C0A) reply: status byte, then freq LE32, serv, rssi, stereo, rds, mute,
    sinr, intf (fm30:61-63).
  - TUNE (0x5401): Command Status after about 50 ms, then async 0x04 and 0x01 TUNE_STATUS
    (sub_event 00) 60-120 ms later (fm30:56-60; tool31:42-46).
  - SEEK (0x4C0E {0, 7, dir}): Command Status, then 0x12 after 0.48-0.80 s, then 0x01 with
    sub_event 02 about 40-50 ms later (tool31:93-114; fm30:96-102).
  - Seek wraps at the band edge: up from 107.9 stopped at 91.3 (fm30:96-102).
  - Stereo and RDS-sync flags read 1 on good stations without any RDS command; stereo toggles at
    107.3 (live31:15-34).
- **Audio port.** INT_FM_TX, AFE port 0x3005, AFE param 0x00010211, as four local test patches
  (src/patches/river-test31/0001-0004; FM doc §5, §9). Playback is a software loop from
  `hw:0,1` (scripts/river-radio-audio.sh:34-42). Still open: putting the port into the daily
  kernel (worklist.md:396).

## 3. Mainline framework and model drivers

Two in-tree phone FM models are gone:

- TI wl128x was removed in 945215ee45e6 (2024-10-28, 4,247 lines). Reason: dead code after its
  ti-st shared transport was removed (78fe66360ed6, quoted in that commit).
- TI wl1273 was removed in 103b0cfc9ab6 (2025-06-25) plus its ASoC part in a46e95c81e3a, because
  it was on Arnd Bergmann's unused-driver list
  (https://lore.kernel.org/lkml/a15bb180-401d-49ad-a212-0c81d613fbc8@app.fastmail.com/).
- Both stay readable with `git show 945215ee45e6^:drivers/media/radio/wl128x/...` and
  `git show 103b0cfc9ab6^:drivers/media/radio/radio-wl1273.c`.
- The newest radio driver added is raremono, 21326c461e10 (2013-12-13).

What to copy from which:

| Need | Model | Where (K:) |
| --- | --- | --- |
| Registration: v4l2_device, ctrl handler, `vdev.lock`, `VFL_TYPE_RADIO` | si470x I2C | drivers/media/radio/si470x/radio-si470x-i2c.c:356, :362-365, :376, :379, :444 |
| Power on first open, off on last close (`v4l2_fh_is_singular_file`) | si470x I2C | radio-si470x-i2c.c:172-193, :205 |
| File ops, ioctl ops table | si470x common | radio-si470x-common.c:559-565, :770-778 |
| Band table in 1/16 kHz, ENUM_FREQ_BANDS | si470x common | radio-si470x-common.c:133-170, :742-749 |
| G_TUNER fill (rxsubchans, signal 0..0xffff) | si470x common | radio-si470x-common.c:600-655 |
| Blocking seek, timeout, ENODATA | si470x common | radio-si470x-common.c:294-360 |
| RDS ring, read(), poll() | si470x | radio-si470x-i2c.c:241-324; radio-si470x-common.c:459-534 |
| RDS as controls (PS, RT, PTY...) | miropcm20 | drivers/media/radio/radio-miropcm20.c:243, :457-467 |
| Removal under an open file | raremono | drivers/media/radio/radio-raremono.c:162-173, :272, :283-285 |
| Child of `qcom,wcnss`, open a channel by name | btqcomsmd | drivers/bluetooth/btqcomsmd.c:151-159, :211-226 |
| IRQ callback -> completion or work item | wcn36xx | drivers/net/wireless/ath/wcn36xx/smd.c:3239-3322 |
| `qcom_wcnss_open_channel` | wcnss_ctrl | drivers/soc/qcom/wcnss_ctrl.c:279-290 |
| Firmware-command radio with signal scaling | si476x | drivers/media/radio/radio-si476x.c:442, :1028-1047 |
| Protocol as a working V4L2 driver (out of tree) | vince 0035-0041 | see §6 |

Notes:

- Do not copy wl128x's `V4L2_CAP_AUDIO`: v4l2-compliance rejects it on a radio node
  (comp.cpp:705-707).
- Do not give the control handler the vdev mutex. vince did, and `video_ioctl2` plus
  `v4l2_query_ext_ctrl` deadlocked (vince 0036). si470x keeps the handler's own lock.
- `rpmsg_create_ept` returns NULL on error (K:drivers/rpmsg/rpmsg_core.c:110-119), and
  `qcom_smd_create_ept` returns NULL for a busy channel (K:drivers/rpmsg/qcom_smd.c:912-921).
  btqcomsmd.c:155 and wcn36xx main.c:1617 check only `IS_ERR`. The new driver must check
  `IS_ERR_OR_NULL` (a pre-existing bug in those two, not ours to fix here).

## 4. Design proposal

### 4.1 Files

- `drivers/media/radio/radio-wcnss.c` (new, one file). Avoid "iris" in the name:
  `drivers/media/platform/qcom/iris/` is Qualcomm's video codec driver
  (K:drivers/media/platform/qcom/iris/iris_instance.h:18-30) **(inference: the name is a choice)**.
- `drivers/media/radio/Kconfig` (+~15) and `Makefile` (+1). Dependencies follow BT_QCOMSMD's
  pattern: `RPMSG || (COMPILE_TEST && RPMSG=n)` and the same for `QCOM_WCNSS_CTRL`, plus
  `VIDEO_DEV` (K:drivers/bluetooth/Kconfig:456-459). The `!QCOM_WCNSS_CTRL` stub is a non-inline
  `static` that WARNs (K:include/linux/soc/qcom/wcnss_ctrl.h:14-21).
- Binding and DT (only for the DT-child route, §4.2).
- Test config: `CONFIG_MEDIA_RADIO_SUPPORT` is unset today (src/config-7.1.3-msm8953:3491);
  `VIDEO_DEV=m` (:3497), `QCOM_WCNSS_CTRL=m` (:5990). The test kernel needs
  `MEDIA_RADIO_SUPPORT`, `RADIO_ADAPTERS` and the new option as `=m`.

### 4.2 Binding: DT child or rpmsg name

Two routes.

- **(a) DT child of `qcom,wcnss`.**
  - The binding already says WCNSS has "a BT, WiFi and FM radio block"
    (K:Documentation/devicetree/bindings/soc/qcom/qcom,wcnss.yaml:13-15), but defines only
    `bluetooth` and `wifi` children and has `additionalProperties: false` (:42-99). An `fm` child
    needs a binding change.
  - Compatible candidates: `qcom,wcnss-fm` (follows `-bt`/`-wlan`) **(inference)**; Riegel p2 used
    `qcom,wcnss-radio`; downstream used `qcom,iris_fm` (FM doc stock.dts:10151-10152). The name and
    wording are Alexander's choice.
  - Node beside bluetooth/wifi under `wcnss_ctrl` (K:arch/arm64/boot/dts/qcom/msm8953.dtsi:2826-2849),
    `status = "disabled"` in the SoC file and enabled per board **(inference: antenna wiring is
    board-specific)**.
  - wcnss_ctrl populates children only after NV download and cold boot
    (wcnss_ctrl.c:292-314) and depopulates them on remove (:337-343). So `/dev/radio0` appears once
    Pronto is up and vanishes on a WCNSS restart.
  - Probe: `wcnss = dev_get_drvdata(pdev->dev.parent)` (as btqcomsmd.c:151); keep the handle;
    do not open the channel yet.
- **(b) `rpmsg_driver` matched on the name "APPS_FM"**, no DT change (precedent:
  K:drivers/net/wwan/rpmsg_wwan_ctrl.c:148-152).
  - qcom_smd registers such a device only if the remote has put the channel in OPENING or OPENED
    (qcom_smd.c:1284-1309).
  - vince binds exactly this way (0035 patch:818-827) and carries no qcom_smd patch (all 43 series
    patches listed on GitHub). vince has the same chip, `qcom,wcn3660b`
    (msm8953-xiaomi-common.dtsi:433-434; river.dts:1298-1299). **(inference)** Pronto probably
    announces APPS_FM on river too.
  - Our logs do not settle it: they only show apps-side `set_state(APPS_FM, ...)` lines from our
    own tool (fm30:7-8, :31-33).
  - Caveat **(inference)**: an rpmsg_driver with a `.callback` gets its endpoint at probe, which
    would hold the channel and lock out river-radio.py. It would need no default callback and an
    endpoint created on first open; whether that works with qcom_smd is unverified.
- **Choice.** Do the read-only check first (§8 Q1). For the prototype, route (a) is the known
  path (btqcomsmd works on river). Route (b) avoids the binding discussion but needs a
  machine-independent gate instead of vince's `of_machine_is_compatible("xiaomi,vince")`
  (0035 patch:700-706).

### 4.3 Channel ownership

- One owner per channel: a second create fails with "channel %s is busy" (qcom_smd.c:919-921).
  The kernel driver and river-radio.py exclude each other.
- Open `APPS_FM` with `qcom_wcnss_open_channel(wcnss, "APPS_FM", cb, priv)` on the **first** open
  of `/dev/radio0`, run init, and on the **last** close send DISABLE_RECV and destroy the endpoint.
  This is a deliberate choice: opening at probe (btqcomsmd, vince) would lock river-radio.py out
  for good. Downstream also closed SMD on close (R:5223-5262).
- Proven harmless: open, hold 2 s, close with no commands (fm30:22-33). Holding the channel for a
  long session is untested.

### 4.4 Transport, locking and async events

- The SMD receive callback runs in hard IRQ (qcom_smd.c:642-656, devm_request_irq at :1421;
  `ept->cb` at :544-561). It must not sleep, must copy, and should always return 0 (a negative
  return leaves the packet in the FIFO, :561-566).
- **One command in flight.** A mutex serialises commands. A pending slot holds {opcode,
  completion, reply buffer}. The callback completes it only when the Command Complete (0x0F) or
  Command Status (0x10) opcode matches. Downstream completed whatever was pending (R:1903-1937)
  and could let a late reply complete the next command after -EINTR (R:1352-1356) **(inference on
  the consequence)**. Wait killably, or keep the slot reserved until the late reply arrives.
- Timeout: downstream allows 10 s (scratch iris/radio-iris.h:101). Observed replies take 1-31 ms
  (fm30:37-38). Map status bytes to errno with a small table.
- **Two-stage commands.** TUNE and SEEK finish with an async event. Use separate completions:
  "tune done" (0x01) and "seek done" (0x12).
- **Async event demux.** In the callback: copy the event into a small list or kfifo under a
  spinlock and queue a work item (wcn36xx pattern, smd.c:3239-3322). In the work item:
  - 0x01 TUNE_STATUS: update the cache (freq, rssi, stereo, rds); complete "tune done".
    sub_event 00 = tune, 02 = after seek **(inference from logs)**.
  - 0x12: complete "seek done".
  - 0x02 / 0x03 / 0x04: update cached flags. 0x04's bytes 1-2 are of unknown meaning (they do not
    equal the next 0x01's sinr/intf: tool31 `00 02 69` vs `02`/`6d`; fm30 `00 04 63` vs `05`/`65`).
  - 0x08: RDS ring (§4.6).
  - 0x09 / 0x0A: optional RDS controls (§4.6).
  - Anything else: debug log, drop.
- `vdev->lock` = a driver mutex that serialises ioctls (si470x-i2c.c:376). A blocking seek holds
  it, as si470x does. An RDS spinlock guards the ring between the work item and read(). No
  globals (downstream used singletons, R:41-53, R:132).

### 4.5 V4L2 ops mapping

All opcodes below are on the whitelist proven on river (FM doc §3.2, §9) unless marked.
Frequencies are in 1/16 kHz (`V4L2_TUNER_CAP_LOW`), so kHz = f / 16 (U:109).

| V4L2 | FM commands | Completes on / event | Notes |
| --- | --- | --- | --- |
| open (first fh) | open APPS_FM; 4C01; 4C05 {0,1}; 4C06 {0,1,1,1}; 4C16 {07}; 4C03; 4C04 band; 5401 last freq | CC each; 0x01 after tune | Proven order (tool31:23-41; R:5372-5415). On failure 4C02 and close. |
| release (last fh) | 4C02; destroy endpoint | CC | Proven (tool31:123-125) |
| VIDIOC_QUERYCAP | — | — | device_caps TUNER, RADIO, HW_FREQ_SEEK; add RDS_CAPTURE, READWRITE with RDS. No CAP_AUDIO. |
| VIDIOC_ENUM_FREQ_BANDS | — | — | One band 87.5-108 MHz, FM. Band caps = tuner caps exactly. |
| VIDIOC_G_TUNER | 4C0A | CC with station params | rxsubchans STEREO if stereo else MONO, + SUB_RDS if rds sync; audmode = stored; afc 0; signal from rssi (§8 Q4) |
| VIDIOC_S_TUNER | 4C06 {mono?1:0, 1, 1, 1} | CC | Mono untested. Never change band here. |
| VIDIOC_S_FREQUENCY | clamp; 5401 LE32 kHz | CS, then 0x01 (~2 s timeout) | Clamp, do not fail (io.cpp:285-295). Flush RDS ring. Off-grid untested. |
| VIDIOC_G_FREQUENCY | — | — | Cached freq, refreshed by 0x01 |
| VIDIOC_S_HW_FREQ_SEEK | 4C0E {0, 7, dir}; cancel 4C11 | CS, then 0x12, then 0x01 sub 02 | Wrap only. Take the result from the 0x01, not an early 4C0A (its sinr/serv are not settled yet: tool31:99-102). |
| V4L2_CID_AUDIO_MUTE | 4C05 {3 or 0, 1} | CC | Mute 3 untested; only {0,1} proven |
| V4L2_CID_TUNE_DEEMPHASIS | 4C04 emphasis 0=75 us, 1=50 us | CC | 50 us untested; no "disabled" (U:628-631) |
| read() / poll() (RDS) | 4C12 {mask, buf_size 1, 0} on first read | event 0x08 | §4.6; untested |
| V4L2_CID_RDS_RX_* (optional) | 4C13 {PS\|RT} | events 0x09, 0x0A | §4.6; untested |
| (none) | 4C07 SET_ANTENNA | — | Never sent (§4.8) |

Seek details (spec K:Documentation/userspace-api/media/v4l/vidioc-s-hw-freq-seek.rst):

- O_NONBLOCK -> EAGAIN (:58-59). Seek already running -> EBUSY (:136-137).
- The firmware always wraps (fm30:96-102) and the command has no wrap field (U:277-281). Advertise
  only `V4L2_TUNER_CAP_HWSEEK_WRAP` and return EINVAL for `wrap_around = 0`. v4l2-compliance
  allows EINVAL only when that mode's cap is absent, and allows ENODATA (io.cpp:384-404).
- rangelow/rangehigh must match the band. Spacing 200/100/50 kHz -> 4C04 ch_spacing 0/1/2
  (U:633-637); only 200 kHz is proven.
- On timeout or a signal: 4C11, wait for 0x12, restore the old frequency (:53), return ENODATA
  (:133-134). The cancel path and "no station found" are untested.
- Seeks took at most 0.8 s on river; si470x waits 5 s (si470x-common.c:129).

Tuner caps: `LOW | STEREO | FREQ_BANDS | HWSEEK_WRAP`, plus `RDS | RDS_BLOCK_IO` once RDS works.
v4l2-compliance requires CAP_LOW and FREQ_BANDS for radio (io.cpp:111, :116), the union of band
caps to equal the tuner caps, bands that neither overlap nor touch, and G_TUNER's range to equal
the bands' min/max (io.cpp:70-79). One band avoids all of that. Japan bands are optional and
untested (U:710-715); two adjacent Japan bands would fail compliance.

### 4.6 RDS

- **Format to deliver.** `read()` returns 3-byte `struct v4l2_rds_data {lsb, msb, block}`.
  block bits 0-2 = id (A=0, B=1, C=2, D=3, C'=4, invalid=7), 0x40 corrected, 0x80 uncorrectable
  (K:include/uapi/linux/videodev2.h:2161-2176). Caps for raw blocks: tuner
  `RDS | RDS_BLOCK_IO`, device `RDS_CAPTURE | READWRITE` (io.cpp:140-147, :220-222).
- **Order matters.** libv4l2rds accepts blocks only in A, B, C/C', D order and drops a group on
  any out-of-order or error block (rds.c:1377-1420). Emit whole groups only. Use C' for block 3
  when the B-version bit (bit 11 of block B) is set **(inference)**.
- **Ring.** si470x style: overwrite oldest, `wake_up_interruptible`, read() blocks unless
  O_NONBLOCK, poll() combines `v4l2_ctrl_poll` with the queue (si470x-i2c.c:241-324;
  si470x-common.c:459-534). Flush on tune and seek.
- **Source: event 0x08, format unsettled.** The uapi struct says `num_rds_grps`, then per group
  4 x {Msb, Lsb, blockStatus} (U:389, :448-461). The only downstream parser reads 2 bytes per
  block, LSB first, from offset 1, with no status (R:2667-2685). Downstream never handed raw
  groups to userspace (IRIS_BUF_RAW_RDS only at R:5537). Raw groups were never captured on river.
  A capture must come first (§5, §8 Q2).
- **Enable.** 0x4C12 {mask LE32, buf_size LE32, change_filter u8} (U:296-300); downstream used
  buf_size 1 (R:4342). Mask bit n = group type 0A, 0B, 1A, ... (R:2700-2707), so 0xFFFFFFFF
  would mean all **(inference)**.
- **Second path, no 0x08 needed.** 0x4C13 makes the firmware decode PS (0x09) and RT (0x0A)
  itself (R:2897-2980; FM doc:105-108, :160). These can feed `V4L2_CID_RDS_RX_PS_NAME`,
  `_RADIO_TEXT`, `_PTY` with `V4L2_TUNER_CAP_RDS_CONTROLS`. In-tree precedent: radio-miropcm20.c
  (:243, :457-467). dev-rds.rst still says no such receiver exists; that line is stale. It also
  asks for discussion on linux-media first. Order of work: block I/O if the 0x08 format is
  clean; otherwise controls first.
- **Never set the AF-jump bit** (0x10 in 0x4C13, U:609): the firmware would retune by itself.

### 4.7 Power, open/close, suspend, removal

- Power follows open: receiver on at the first file handle, off at the last
  (si470x-i2c.c:172-205). The channel follows the same rule (§4.3).
- **Suspend.** Not settled. vince sends DISABLE and forces mute in a PM suspend hook. Options:
  stop on suspend and restore on resume, or block suspend while the node is open **(inference:
  policy for Alexander; Phosh suspends the phone)**.
- **WCNSS restart.** wcnss_ctrl removes the child (wcnss_ctrl.c:337-343). Use raremono's pattern:
  `video_unregister_device` + `v4l2_device_disconnect` + `v4l2_device_put`, free in the
  v4l2_device release (radio-raremono.c:162-173, :272). Open files then get ENODEV. Untested.

### 4.8 Never exposed

- A compile-time opcode whitelist inside the driver; everything else refused. No private CIDs, no
  raw HCI pass-through, no private ioctls.
- Never sent: all TX (0x5001/5002/5004/5008/5009; no modulator ops), 0x5403, 0x5404, 0x5406,
  0x5407, 0x5408, 0xFC02/FC03/FC04/FC05/FC08 (FM doc §4:269-291).
- **0x4C07 SET_ANTENNA never sent**: the value persists past DISABLE_RECV until WCNSS restarts, and
  1 means no input (FM doc:490-493).
- Not needed, so not in the whitelist: 0x4C08, 4C0F, 4C10, 4C14, 4C15, 4C17, 4C1B, 5402, 5409,
  5801, FC07 (FM doc:282-285).
- Downstream's calibration, default-data, spur table, peek/poke, SSBI, test tone and low-power
  paths (R:726-740, 1179-1239, 3155-3331, 3815-3875, 4447-4474, 4759-5060) stay out.

### 4.9 Audio (separate work, not in the radio driver)

- V4L2 radio devices have no audio I/O ioctls (K:Documentation/userspace-api/media/v4l/dev-radio.rst:35-37).
  Like si470x I2C, the radio driver stays independent of audio.
- Kernel side: the INT_FM_TX AFE port, DAI and routing (src/patches/river-test31/0001-0003) and the
  river back end (0004). Getting it into the daily kernel is its own install with a yes
  (worklist.md:396).
- Userspace side: a UCM entry for FM capture. alsa-lib defines the verbs "FM Analog Radio" and
  "FM Digital Radio" (alsa-lib include/use-case.h:107-108, :132-144). Option: an "FM" capture
  device in the river HiFi verb that sets `MultiMedia2 Mixer INTERNAL_FM_TX` and exposes
  `hw:${CardId},1`; the loop is a PipeWire loopback or the app. Drafts live in
  devices/river/fixes/ucm-drafts/. How PipeWire's ACP treats a non-HiFi verb was not checked
  **(inference: as a separate profile)**.
- xawtv `radio` does its own ALSA capture-to-playback loop
  (https://github.com/mchehab/xawtv3/blob/master/console/radio.c:61-69, :586-590, :775-794). It
  finds the capture device only when the card and `/dev/radioN` share a sysfs parent
  (common/get_media_devices.c:104-127). On river they will not **(inference)**, so pass the ALSA
  device by hand.

## 5. Test plan on river

Every phone step goes on an approval sheet (`devices/river/approvals/river<N>.md`). The module is
a new kernel module, so each first load is on a sheet; anything marked "needs a person watching"
by review needs a fresh yes.

Note: **v4l2-compliance is an RF action, not a read.** It sets the frequency to the band edges
and runs real wrapped and bounded seeks (io.cpp:280-298, :384-399). Sheets must list it as such.

0. **Before the driver** (userspace only, river-radio.py/river-fm.py, existing whitelist):
   - Read-only on a fresh boot, before any FM tool runs: `ls /sys/bus/rpmsg/devices/` for an
     APPS_FM entry (§8 Q1).
   - One short RDS capture sheet: proven init, tune 97.7 or 91.3 (outdoors), 0x4C12
     {0xFFFFFFFF, 1, 0}, log raw 0x08 events for about 30 s; optionally 0x4C13 = PS|RT (0x03) to
     compare with 0x09/0x0A text. Never bit 0x10. Also log 0x02/0x03 events.
   - Same or next sheet, cheap untested values the driver needs: 0x4C11 during a seek; mute
     {3,1} then {0,1}; 0x4C06 mono; 0x4C04 with 100 kHz spacing and a tune to an even frequency.
     Mute 3 and mono are new parameter values of whitelisted opcodes and must be named on the
     sheet.
1. **Desktop only (no phone).** Build the module against river-test31 with W=1, sparse,
   `checkpatch.pl --strict` (K:Documentation/driver-api/media/maintainer-entry-profile.rst:460-504).
   A small harness that replays the logged frames from fm30 and tool31 through the event parser.
2. **Stage A sheet: power, tune, tuner, bands, mute.** RAM-boot the test kernel, load the module.
   Check `/dev/radio0` appears; `v4l2-ctl -d /dev/radio0 --all`; `--set-freq=97.7`, 107.3, 91.3;
   `--get-tuner`. Pass: the same frequencies, stereo and RDS flags and rssi range (about -75 to
   -82 on stations) as river-radio's results (tool31; live31:15-34). Sound through the existing
   `hw:0,1` loop. Check river-radio.py gets "busy" while the node is open and works again after
   close.
3. **Stage B sheet: seek.** `v4l2-ctl --freq-seek=dir=1,wrap=1` and `dir=0`; compare with
   tool31's seeks (107.9 -> 91.3 wrap). Cancel with Ctrl-C during a seek.
4. **Compliance sheet.** `v4l2-compliance -d /dev/radio0` with the newest v4l-utils (river has
   1.32: device.md:130). Required before upstream ("need to pass", maintainer-entry-profile.rst:
   443-458).
5. **Stage C sheet: RDS.** `rds-ctl -d /dev/radio0 --read-rds` (v4l-utils); PS/RT must match the
   firmware's 0x09/0x0A text from step 0.
6. **Apps.** fmtools (`fm`, `fmscan`), xawtv `radio` with the ALSA device given by hand, qv4l2.
   Which apps still work today is not verified **(inference)**.
7. **Robustness.** Wi-Fi and BT stay up during a long session; a WCNSS restart while the node is
   open (needs its own yes: it restarts the firmware); suspend while playing.

## 6. Upstream route and prior art

Prior art:

- **Riegel 2017.** p1 "add radio iris": +6,974 lines, `depends on QCOM_SMD`, old
  `smd_named_open_on_edge`, compatible `qcom,iris_fm`. p2 converts to
  `qcom_wcnss_open_channel(... "APPS_FM" ...)` (p2:201-209) and renames the compatible to
  `qcom,wcnss-radio`; it has bugs such as `kmalloc(sizeof(radio_data))`. Gists created 2018-09-07.
  No list posting found.
- **vince 2026** (Xiaomi Redmi 5 Plus, msm8953, WCN3660B). 0034 INT_FM_TX audio (port id 137, not
  our 150; also patches apq8016_sbc.c), 0035 receive-only rpmsg V4L2 bridge (880 lines: C 624,
  header 172, test 82), 0036 control-lock deadlock fix, 0037 the 18-byte RX_ENABLE reply
  (byte-identical to fm30:38; its "opaque" 12 bytes are recv_conf), 0041 offline compliance fixes
  (clamp, EINVAL for no-wrap seek, control events). No RDS; signal is service/no-service
  (fixes/fm-radio.md:67-70). 0041 was tested offline under ASan/UBSan; nothing shows
  v4l2-compliance passing on a phone. Patches are GPL-2.0-only with the author's Signed-off-by.
  Whether the repo has a statement on tool-generated code was not checked.
- **pmOS**: issue #2431 says FM is unsupported on all devices
  (https://gitlab.com/postmarketOS/pmaports/-/issues/2431; not re-fetched).
- lore could not be searched directly (HTTP 403). "Never posted" is likely, not proven.

Where pieces could go (each a separate series; the radio driver must not depend on audio):

| Piece | List / tree | Maintainers (K:MAINTAINERS) |
| --- | --- | --- |
| Radio driver | linux-media, drivers/media/radio | Mauro Carvalho Chehab (:16234-16241), Hans Verkuil (V4L2 core, maintainer-entry-profile.rst:413-416); Bryan O'Donoghue for Qualcomm media drivers (:431-433) |
| `fm` child in qcom,wcnss.yaml | devicetree + linux-arm-msm | the yaml lists stale addresses (:9-11); current ARM/QUALCOMM: Bjorn Andersson, Konrad Dybcio (:3326-3330) |
| msm8953.dtsi node | linux-arm-msm | as above |
| INT_FM (and BT SCO 0x3000-0x3002) AFE ports, with the q6apm `cfg = {}` fix as its own patch | linux-sound | Srinivas Kandagatla (:21639-21643) |
| river DTS, river machine driver | msm8953-mainline fork | no tool-assisted work (docs/upstream/README.md:28) |

Lab rules:

- Kernel lists accept tool-assisted work only with disclosure. Per
  K:Documentation/process/coding-assistants.rst:30-36, :44-59 the human adds Signed-off-by and an
  `Assisted-by:` tag names the tool; generated-content.rst asks for disclosure and warns of extra
  scrutiny. Alexander signs off (docs/upstream/kernel.md:26).
- msm8953-mainline and Nura refuse tool-assisted work. River DTS and fork-side pieces are
  Alexander's own work only.
- These notes are research. No commit messages, cover letters, binding wording or list mail were
  drafted.
- Removal history: wl1273 went as unused. **(inference)** A new radio driver needs real users and
  someone to keep it working. 30+ WCN3620 and 14 WCN3660B boards in the tree could use it
  (`git grep` of DTs); whether each wired an antenna is board-specific. A joint driver tested on
  river and vince would be a stronger case **(inference)**. Reusing vince code means keeping
  Andriiuk's copyright and Signed-off-by.
- Hans Verkuil reviewed the 2020 KT0913 submission and asked for current v4l2-compliance and
  clamping (https://www.mail-archive.com/linux-kernel@vger.kernel.org/msg2238022.html; quote from
  a search summary, not re-fetched). Neither KT0913 nor RTC6226 is in the tree.

## 7. Steps and rough effort, in order

All efforts are estimates **(inference)**.

1. **Research** - done (this file).
2. **Vince comparison** - desktop, about half a session: opcodes, reply parsing, allowlist,
   compliance fixes against FM doc §3-9 and our logs.
3. **Two phone checks** - one sheet, about 15 minutes of phone time: rpmsg listing (read-only),
   RDS capture, untested values (§5 step 0).
4. **Prototype stage A** (power, tune, tuner, bands, mute, deemphasis; ~500 lines) - 1-2 sessions
   desktop, one sheet.
5. **Stage B, seek and cancel** (~100 lines) - 1 session, one sheet.
6. **Compliance clean** - 1 session plus one sheet (RF action).
7. **Stage C, RDS** (~150-250 lines) - 1-2 sessions, one sheet. Depends on step 3.
8. **Audio port into the daily kernel** - separate install with a yes; UCM FM entry.
9. **Upstream decision** - Alexander: route (a) or (b), name and compatible, contact with vince's
   author, an RFC to linux-media in his own words.

## 8. Open questions

1. Does Pronto announce APPS_FM by itself (an `APPS_FM` entry under `/sys/bus/rpmsg/devices/` on a
   fresh boot)? vince suggests yes. Decides route (a) or (b).
2. Event 0x08 layout: 3 bytes per block with status (U:448-461) or 2 bytes, LSB first
   (R:2679-2685)? What does blockStatus mean? How many groups per event with buf_size 1?
3. What does 0x4C0E do when no station is found (final event, frequency, time)? Does a bounded
   (no-wrap) mode exist?
4. Signal scaling: si476x's `(rssi + 128) * 257` (radio-si476x.c:442) gives only about 2,800-13,600
   here; a clamped -120..-60 dBm map is the alternative. Is rssi dBm at all? It understates what
   is audible (FM doc:486-494).
5. Does 0x5401 accept frequencies off the 0x4C04 grid? Do 76 MHz/Japan limits work?
6. Side effects of holding APPS_FM long-term, or FM on during heavy Wi-Fi/BT traffic.
7. Suspend policy (§4.7).
8. Antenna: 0x4C07 has no standard control and persists; leave the firmware default? Is a board
   property needed?
9. RDS controls (firmware PS/RT) vs block I/O first; the controls need a linux-media discussion
   (dev-rds.rst).
10. Is there appetite at linux-media for a new radio driver? Is vince's author planning to
    upstream? (Alexander asks; no text drafted here.)
11. Was any WCNSS FM patch ever posted? Alexander can check
    https://lore.kernel.org/all/?q=APPS_FM and ?q=radio-iris in a browser.

## 9. Corrections from the verification

The research was checked against the sources. Corrections applied above:

1. **Channel owner.** One draft said the driver should own APPS_FM for its lifetime, like
   btqcomsmd. That locks river-radio.py out ("busy", qcom_smd.c:919). This file chooses
   first-open/last-close on purpose (§4.3). vince opens at probe.
2. **Riegel's port.** Only p1 uses `smd_named_open_on_edge`; p2 converts it to
   `qcom_wcnss_open_channel` and `qcom,wcnss-radio`.
3. **vince and compliance.** vince's compliance fixes were tested offline (ASan/UBSan), not by a
   v4l2-compliance pass on a phone.
4. **vince's chip and reply.** Answerable without the phone: vince is WCN3660B like river, and its
   RX_ENABLE frame is byte-identical to ours (fm30:38).
5. **RX_ENABLE length.** The frame is 18 bytes; 16 (0x10) is the plen.
6. **Early 0x4C0A after a seek.** Only the frequency is fresh; sinr/serv are not yet (tool31:99-101).
   Take seek results from the 0x01 with sub_event 02.
7. **Event 0x04 bytes 1-2.** Not the next 0x01's sinr/intf (values differ). Meaning unknown.
8. **RDS controls precedent.** dev-rds.rst's "no such receiver" is stale: radio-miropcm20.c
   implements RDS_CONTROLS (:243, :457-467).
9. **Compliance band rules are stricter.** Band caps' union must equal tuner caps; bands must
   neither overlap nor touch; G_TUNER range = bands' min/max (io.cpp:70-79).
10. **Removals.** Only wl1273 was removed as unused; wl128x went as dead code after ti-st was
    removed (78fe66360ed6).
11. **Citations.** Kconfig deps are `RPMSG || (COMPILE_TEST && RPMSG=n)` style and must include
    RPMSG; WCN3620 board count is 30, not 29; the 10 s timeout is in downstream
    `include/media/radio-iris.h:101`, not the local tree.
12. **Size.** Re-anchored to vince (624 + 172 lines, no RDS). 800-1,100 with RDS is plausible;
    1,000-1,500 is probably high.
13. **Added from the verification:** vince as evidence for the DT-less route; vince's hard
    `xiaomi,vince` gate (0035:700); the control-lock deadlock (0036); suspend handling;
    v4l2-compliance as an RF action; audio port ids differing between forks (137 vs 150); stale
    maintainer addresses in qcom,wcnss.yaml; si470x I2C is "Odd Fixes" (MAINTAINERS:24435).

## 10. Read-only check on the daily kernel (2026-12-12, river29)

`/sys/bus/rpmsg/devices/remoteproc1:smd-edge.APPS_FM.-1.-1` exists on a normal boot, with
`modalias` `rpmsg:APPS_FM` and **no driver bound** (next to `APPS_RIVA_BT_ACL/CMD`). So the
firmware announces the channel by itself, and an `rpmsg_driver` matching the name `APPS_FM` would
bind without any device-tree change (section 4.2, the rpmsg-name option). A DT child under
`qcom,wcnss` stays the option that matches the existing bluetooth/wifi children.

## 11. Decisions (Alexander, 2026-12-12)

- Write our own driver (not a joint driver with the vince author; the vince driver is a reference
  only, GPL-2.0-only, nothing copied).
- Match by channel name: an `rpmsg_driver` with id `APPS_FM`, no device-tree change.
- Signal scaling: decide with the prototype.
