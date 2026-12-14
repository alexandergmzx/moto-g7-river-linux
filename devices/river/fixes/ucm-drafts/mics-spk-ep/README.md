# river UCM profile with Speaker and Earpiece (mics-spk-ep, 2026-12-12)

Successor of `mics-spk` (installed 2026-12-12, `HiFi.conf` `a5476205…`). Only `HiFi.conf`
changes; `river-cs47l35.conf` (`4e906829…`) and the `conf.d` symlink stay as installed.

| File | SHA-256 |
| --- | --- |
| `usr/share/alsa/ucm2/Motorola/river/HiFi.conf` | `3b973fd5976eb43f8746dc882e3663caa45a48a57c963f055599743d5e27de4f` |

## What changed against mics-spk

- New device **Earpiece**: codec SPKOUT (class-D) fed by SLIMRX1 and SLIMRX2 at 26 each
  (-6 dB, a mono sum; identical L/R gives 0 dB). Level 'Speaker Digital Volume', capped by the
  kernel at 104 (-12 dB, component `river-epcap:104`), used as hardware volume: its dB table is a
  plain 0.5 dB/step scale, so 100 % = 104 = -12 dB. river27 measured SLIMRX1 alone (0 dB) clean
  at 64-104 with a -20 dBFS tone (`devices/river/logs/2026-12-12-river27.txt`).
- Offered only when both `river-epcap:104` and `river-spkcap:817:8` are announced (a RegexMatch
  on the fixed component string), because its conflict list names Speaker.
- `ConflictingDevice [ "Headphones" "Speaker" ]`; priority 50 (Headphones 300, Speaker 100):
  never chosen by itself.
- The verb now also pins 'Speaker Digital Switch' off and 'SPKOUT Input 1/2' to None.
- Header text: PulseAudio is the sound server.

## Parse check

On the phone (alsa-lib 1.2.16), from a `/tmp` copy of the UCM tree with
`ALSA_CONFIG_UCM2=/tmp/ucm2t alsaucm -c hw:0 list _devices/HiFi`: Headphones, Mic, Mic2, Mic3,
Speaker, Earpiece; `PlaybackVolume/Earpiece/HiFi` = 'Speaker Digital Volume'; Earpiece conflicts
with Speaker and Headphones.

## Install (a phone write: needs a yes) and undo

    scp devices/river/fixes/ucm-drafts/mics-spk-ep/usr/share/alsa/ucm2/Motorola/river/HiFi.conf user@172.16.42.1:/tmp/HiFi.conf
    # on the phone: sha256sum /tmp/HiFi.conf (3b973fd5…), then
    sudo install -m644 /tmp/HiFi.conf /usr/share/alsa/ucm2/Motorola/river/HiFi.conf
    pulseaudio --kill    # it restarts by itself and reads the profile again

Undo: install `devices/river/fixes/ucm-drafts/mics-spk/.../HiFi.conf` (`a5476205…`) the same way.
