# Linux FM radio

## Shared V4L2 client

Run the Python 3 client on a system with an accessible radio receiver.
River's daily kernel riverX18 has the FM receiver; its driver, `radio_wcnss_fm`, is loaded only when needed. The
[radio app](phone-apps.md) loads it while it is open. For the client alone, load the driver by hand. See also the
[driver patches](../../patches/fm/README.md) and [first test](../../devices/river/approvals/riverX03.md).

```sh
scripts/fm-radio list
scripts/fm-radio --device /dev/radio0 status
scripts/fm-radio tune 107.3
scripts/fm-radio seek up
scripts/fm-radio rds --mhz 107.3 --seconds 30
scripts/fm-radio listen 107.3 --profile external
scripts/fm-radio listen 107.3 --profile route.json --minutes 10
```

The default node is /dev/radio0. Frequencies are MHz. The client uses tuner
zero, checks advertised bands, reads back the actual frequency and reports
unsupported hardware seek or RDS block capture. RDS output contains block
number, hexadecimal data and flags. A timeout means no blocks arrived.
Standalone commands close their handle. Use listen to hold a station open,
then Ctrl+C to stop. A second client may tune the same active receiver.

For a radio with its own audio output choose `external`. For a receiver with
a separate ALSA capture device, save a JSON profile with the actual PCM and
output names. Use only a capture input known to carry FM.

```json
{"route":"pulse","capture":"hw:1,0","playback":"my_sink","rate":48000,"channels":2}
```

The pulse route uses arecord and paplay with PulseAudio or PipeWire-Pulse.
For direct ALSA use arecord and aplay with a playback PCM instead.

```json
{"route":"alsa","capture":"hw:1,0","playback":"plughw:0,0","rate":48000,"channels":2}
```

Both routes use signed 16-bit little-endian PCM. Select 32000, 44100 or
48000 Hz and one or two channels. They leave mixer routing to the user.
Set a comfortable output level before listening.

On River use `scripts/fm-radio listen 97.7 --profile river` for headphones or
`--profile river-speaker` for the capped loudspeaker under an approved sheet.
Both routes use the adjacent
river-radio-audio.sh helper and the same RIVER_PIN environment setup as the
legacy tool. Keep the earphones inserted. Do not run the legacy receiver
daemon alongside the kernel driver. The [X03 tests](../../devices/river/logs/2026-12-13-riverX03-desk.txt)
confirmed audible speaker reception at **97.7 MHz** in mono and verified
cleanup. The [X04 run](../../devices/river/logs/2026-12-13-riverX04-suspend.txt)
confirmed playback after suspend. Wait for the listener to confirm readiness
before starting any loudspeaker check. Use that station first on River. The listener heard mostly static
on 107.3 MHz. Skip 95.9 even if its signal reading is higher. The confirmed
sample used a temporary 100% sink setting with the existing hardware caps. The normal volume
remains 60% with a 70% ceiling. Other receivers still need hardware tests.

### Station name and RadioText

On a driver that exposes decoded RDS controls, keep the receiver tuned
while watching for firmware updates.

```sh
scripts/fm-radio --device /dev/radio0 rds-text 97.7 --seconds 60
```

River enables RDS on receiver startup. This command prints new station-name
and RadioText values from the V4L2 controls, including on X06. It works
independently of raw block capture and leaves firmware integrity flags
unchanged. The raw `rds` command remains available for diagnostics. Weak
reception or a station without RDS can leave the text controls empty.

## Legacy River userspace receiver

`scripts/river-radio.py` turns river's FM receiver on, plays it to the earphones or the
loudspeaker, and takes `tune`, `seek` and `status` commands while it plays. It is a local test
tool for the lab, built on the probe and the live-listening scripts of 2026-12-12
([research](../research/river-fm-2026-12-12.md), [live log](../../devices/river/logs/2026-12-12-river31-fm-live.txt)).
It is not meant for submission anywhere. The [river31 run](../../devices/river/logs/2026-12-12-river31-radio-tool.txt) tested the original tool.

## What it needs

- The **river31** kernel booted from RAM: FM audio (`INT_FM_TX`, `hw:0,1`) is required.
  `rpmsg_ctrl` and `rpmsg_char` loaded, as for `river-fm.py`.
- **Earphones in the jack.** They are the antenna, also when playing to the loudspeaker.
- On the phone, in one folder (for example `/tmp`): `river-fm.py`, `river-radio.py`,
  `river-radio-audio.sh`, `river-radio-post.sh`. The daemon imports `river-fm.py` from its own
  folder and uses its whitelist unchanged.
- The phone's user (`user`, uid 10000) with `sudo`; battery V_est at least 3.75 V.
- The phone's sudo PIN in the environment variable `RIVER_PIN`. `start` refuses to run without
  it; `stop` needs it only when the daemon does not stop on request. `start` passes it on to
  the audio unit and its clean-up script. The value is never stored in the repo (it is in
  `devices/river/private.md`, git-ignored).

## Commands

Run as the phone's user, not as root:

```sh
read -rs RIVER_PIN && export RIVER_PIN        # type the PIN; it is not echoed or saved
python3 /tmp/river-radio.py start 107.3              # earphones, stops by itself after 30 min
python3 /tmp/river-radio.py start 97.7 --speaker --minutes 10
python3 /tmp/river-radio.py status                   # 97.7 MHz  signal -80 dBm?  SINR 17  stereo  RDS
python3 /tmp/river-radio.py tune 91.3
python3 /tmp/river-radio.py seek up                  # or: seek down
python3 /tmp/river-radio.py stop
```

- `start` launches two units: the root unit `river-radio` (the daemon, which owns the receiver
  and serves `/run/river-radio.sock`) and the user unit `river-radio-audio` (routing and
  playback). `stop` stops the audio first, then the daemon.
- Frequencies: 87.5 to 108.0 MHz on a 100 kHz grid. Test stations: La Z 107.3, 97.7, 91.3.
- A seek waits up to 20 s for the firmware's search-complete event, else cancels the search
  and reports where it stopped.
- "signal" and "SINR" are the chip's raw bytes read as signed 8-bit; the dBm unit is an
  inference (printed as `dBm?`), and the chip understates what is audible (La Z read -114 and was clear).
- Logs: `/tmp/radio/daemon.txt` (every command and event, as `river-fm.py` prints them) and
  `/tmp/radio/audio.txt`.

## Safety

- **Never SET_ANTENNA 1** (0x4C07): it reads -117 on every channel and the value stays in the FM
  core until a reboot. The daemon never sends 0x4C07 at all (it refuses it in code, and the
  unit is started with `FM_ANTENNA` unset). Nothing on the never-send list can be sent: every
  command goes through `river-fm.py`'s `cmd()` whitelist.
- The receiver is always disabled (0x4C02) when the daemon ends: on `stop`, on SIGTERM, SIGHUP
  or SIGINT, on any failed FM command, and at the time limit (`--minutes`, at most 120; the
  units also carry `RuntimeMaxSec`). Stop it with `river-radio.py stop` (audio first, then the
  receiver); `sudo systemctl stop river-radio` also works; never `kill -9`. When the audio side
  stops on its own (battery, kernel message, routing, sink gone), it stops the daemon too.
- Audio checks every 2 s, as in `fm-live.sh`: daemon alive, routing unchanged, no DSP/FM kernel
  message, battery V_est at least 3.75 V. On the headphones the volume starts at 60 % and is capped at 70 %;
  on the loudspeaker the phone's own slider decides. `FM_BOOST=1`, or Boost in the app, plays a weak
  station about 12 dB louder on the loudspeaker, hiss included.
  For the loudspeaker the Speaker profile is switched before any routing and its gains are
  checked against the caps. On every exit the FM input is unrouted, `SLIMBUS_0_TX` and the mic
  source are restored and the Headphones profile comes back (`river-radio-post.sh` repeats
  that as `ExecStopPost`).
- Keep sessions short (Alexander, 2026-12-12). Running it on the phone follows the lab's safety rules: it
  boots no kernel and writes no partition, but a run needs a sheet or his yes.

## Tests

`python3 tests/river-radio/test_daemon.py` runs the daemon on the desktop against a fake
firmware (no phone): command parsing, the socket protocol, seek and cancel, and the
receiver-off path on stop, signals, failures and the time limit.
