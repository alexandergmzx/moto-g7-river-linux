# river UCM profile with Speaker (mics-spk, 2026-12-12)

Successor of `mics-v2` (installed 2026-12-12, `HiFi.conf` `04baac49…`). Only `HiFi.conf`
changes; `river-cs47l35.conf` and the `conf.d` symlink stay as installed.

| File | SHA-256 |
| --- | --- |
| `usr/share/alsa/ucm2/Motorola/river/HiFi.conf` | `a5476205b9740d55ca6014b4064aef2f13fcbe42f4af2895fbe71885585a0d88` |

## What changed against mics-v2

- New device **Speaker** (only with the card component `river-spkcap:817:8`): SLIMRX1+SLIMRX2
  (-6 dB each, mono) -> LHPF1 high-pass (Motorola's 0xF0C4) -> AIF1TX1 -> CS35L41.
  SPK Digital 817 (0 dB) and SPK Analog 8 (8.5 dB), the kernel caps, measured clean to a
  0 dBFS sine and 20 s of pink noise by the phone's own far mic
  (`devices/river/logs/2026-12-12-river26-spk-selftest.txt`).
- **Software volume**: the amp's digital volume has a kernel-capped range (817) but an uncapped
  dB table (+12 dB), which ACP rejects as hardware volume; so the profile fixes it at 0 dB and
  the sound server scales the signal. 100 % = full scale = the measured ceiling.
- `ConflictingDevice [ "Headphones" ]` on Speaker only; alsa-lib makes it mutual. (A line in
  Headphones naming Speaker broke the whole verb on kernels without the speaker component.)
- Priority: Headphones 300, Speaker 100. Without jack detection the speaker is never chosen by
  itself; pick it in the sound settings.
- The verb still pins every AIF1TX input to None first; only the Speaker device routes AIF1TX1
  and its DisableSequence unroutes it and sets the quiet values (577 / 0).

## Sound server on river's Nura

PulseAudio is the sound server (package `postmarketos-base-ui-audio-backend-pulseaudio`).
`pulseaudio-wireplumber` ships `/usr/share/wireplumber/wireplumber.conf.d/51-pulseaudio.conf`
with `hardware.audio = disabled`: WirePlumber manages no sound card (`pw-dump`: no alsa_card).
So PulseAudio is the only owner of the card's UCM state. Do not turn PulseAudio's autospawn
off: Phosh, callaudiod and gsd talk to it.

## Parse check (desktop alsaucm, card variables substituted)

Components "river-hpcap:120 river-incap:128 river-spkcap:817:8": rc 0, Headphones, Mic, Mic2,
Mic3, Speaker (Headphones lists Speaker as conflicting). "river-hpcap:120 river-incap:128" and
"": rc 0, no Speaker.

## Install (a phone write: needs a yes) and undo

    scp devices/river/fixes/ucm-drafts/mics-spk/usr/share/alsa/ucm2/Motorola/river/HiFi.conf user@172.16.42.1:/tmp/HiFi.conf
    # on the phone: sha256sum /tmp/HiFi.conf (a5476205…), then
    sudo install -m644 /tmp/HiFi.conf /usr/share/alsa/ucm2/Motorola/river/HiFi.conf
    pulseaudio --kill    # it restarts by itself and reads the profile again

Undo: install `devices/river/fixes/ucm-drafts/mics-v2/.../HiFi.conf` (`04baac49…`) the same way.
