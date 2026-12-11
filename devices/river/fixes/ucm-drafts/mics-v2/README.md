# UCM2 draft mics-v2: built-in microphones for river26 (not installed)

LOCAL TEST ONLY, not for submission. The installed headphone profile ([../../ucm/](../../ucm/))
plus three capture devices. Written for the river26 kernel (branch `river-test26`: river21b +
river22's mic commits + river23's amplifier commits + river25's MCLK2 commit). The mics record
only with the codec's 32 kHz MCLK2 (river25, [log](../../../logs/2026-12-12-river25-mics.txt)).
Replaces the river22 draft [../mics/](../mics/), which used the wrong control name `IN1L Mux`.

## What changed against the installed profile

- `Motorola/river/river-cs47l35.conf` and the symlink `conf.d/river/river-cs47l35.conf`
  (to `../../Motorola/river/river-cs47l35.conf`): unchanged, byte-identical.
- `Motorola/river/HiFi.conf`:
  - `SectionDevice."Headphones"`: byte-identical to the installed one (checked with `diff`
    on the extracted section and on `alsaucm dump text`).
  - Verb enable adds, before the existing playback routing: `IN HPF Cutoff Frequency` 40Hz
    (stock), `SLIMTX1 Input 1` and `SLIMTX2 Input 1` None (start unrouted, as stock's init),
    and after it `MultiMedia2 Mixer SLIMBUS_0_TX` 1. Verb disable clears that routing first.
  - New devices, one active at a time (each lists the other two as conflicting):

    | UCM device | Comment (shown by PipeWire) | Mic | Input | CapturePriority |
    | --- | --- | --- | --- | --- |
    | `Mic` | Bottom microphone | Mic1 | IN1L, analog mux A, MICBIAS2A | 300 (default) |
    | `Mic2` | Top microphone | Mic2 | IN2L, MICBIAS2A + GP switch | 200 |
    | `Mic3` | Back microphone | Mic3 | IN2R, MICBIAS2B | 100 |

    All three: `CapturePCM hw:${CardId},1` (MultiMedia2), 48000 Hz, 2 channels. The chosen
    input feeds both SLIMTX1 and SLIMTX2 (dual mono): the back end is fixed at 2 channels
    (river-madera.c:153-154), and every Linux capture so far was 2 channels (river25: only
    SLIMTX1 routed, channel 2 exact zero). Mono on hw:N,1 was never tried.
    Enable: levels (mux, HPF on, PGA 12, digital 128 = 0 dB, SLIMTX mixer gains 32 = 0 dB),
    then routing. Disable: unroute (DAPM powers the input, bias and GP switch down), then the
    PGA back to 0 dB. Bias and GP switch are never written: the river26 device tree routes them
    (IN1AL/IN2L on MICBIAS2A, IN2L on GPSW, IN2R on MICBIAS2B).
    Digital volume goes to PipeWire (`CaptureVolume "INxx Digital Volume"`, element
    `INxx Digital`) only when the card components contain `river-incap:128` (the kernel's
    cap at 0 dB). No `CaptureSwitch`: the inputs have no mute control.

## Choices

- **PGA 12 dB** for all three: the value river25 tested (room with music: about -63 dBFS RMS
  at the bottom mic). Stock uses 12 on IN1L in `handset-mic`/`voice-rec-mic`
  (`mixer_paths.xml:749-753`, `:875-877`) and on IN2L in `camcorder-mic` (`:879-882`), and 18
  (the kernel cap) on its raw paths (`:20-23`, `:694-707`, `:961-963`). 18 can come later,
  after a test.
- **Amplifier feeds pinned to None** in the verb's EnableSequence (`AIF1TX1/2 Input 1-4`):
  the CS35L41 sits on a codec-to-codec link, so any source routed into AIF1TX powers the
  speaker without a stream; this profile has no Speaker device (hardware-safety review of
  river26).
- **Mic3 (back) exposed**: it records (river25: +29.4 dB bias on against off, the best of the
  three), and with the rear cameras working (river21b) it is the mic facing the subject when
  filming. Lowest priority, so it is never the default.
- **Headset mic not exposed**: there is no jack-detection driver, so UCM cannot know when a
  4-pole headset is in, and the jack holds a 3-pole line cable to the PC line-in (the mic ring
  would sit on the cable's ground). PipeWire would offer an input that records nothing.
  It returns with JackControl once the jack driver exists (M9).
- **No Speaker, no Earpiece**: the loudspeaker was only tested at -20 dBFS with Alexander
  watching. No `cset` in this file names an amplifier (`SPK ...`), `AIF1TX*`, `SPKOUT*`,
  `SPKDAT*`, `HPOUT2`, DSP, ISRC, bias or IN1R control; the capture path
  (IN -> SLIMTX -> SLIMBUS_0_TX -> MultiMedia2) has no DAPM route to any output.

## Files and SHA-256

| File | SHA-256 |
| --- | --- |
| `usr/share/alsa/ucm2/Motorola/river/HiFi.conf` | `04baac49a5ddfb805d0aacdd86537e3998f711212b0939a3fc139c5db03b9075` |
| `usr/share/alsa/ucm2/Motorola/river/river-cs47l35.conf` | `4e9068290f258f92a5b262585cbbf459367ee68ec4e9cc696f74e7a51e7d3ada` (same as installed) |
| `usr/share/alsa/ucm2/conf.d/river/river-cs47l35.conf` | symlink to `../../Motorola/river/river-cs47l35.conf` (same as installed) |

Installed `HiFi.conf` (headphones only), for the undo: `c4a02b7fb7ad04150bae59710bb3b1b01b9f617adb8ab60ed8a62d07b5a97f6f`.

## Parse check (desktop, nothing on the phone)

The desktop's `/usr/share/alsa/ucm2` copied to the scratch dir, this draft laid over it, and
`ALSA_CONFIG_UCM2=<copy> alsaucm -c <name> dump text` run on alsa-lib's no-hardware path
(`conf.virt.d/<name>.conf`), alsa-utils 1.2.9. Without a card `${CardId}` and
`${CardComponents}` are undefined, so the check copies have them replaced by literals:
with the components string (`river-hpcap:120 river-incap:128 river-spkcap:817:8`), with an
empty one, and the installed profile the same way. All three parse (rc 0). With the
components the Headphones and all three Mic devices carry their volume elements; without,
none does. The Headphones section of the dump equals the installed profile's.
Not checked by alsaucm: the `cset` lines (alsa-lib parses them only when it runs them, and
that needs the card). Every control name and value was checked by hand against the river26
source instead (table in the hand-off notes).

## Install (writes to the phone's system: needs Alexander's yes for these commands)

Only `HiFi.conf` differs from what is installed. From the repository root on the desktop:

    scp devices/river/fixes/ucm-drafts/mics-v2/usr/share/alsa/ucm2/Motorola/river/HiFi.conf user@172.16.42.1:/tmp/HiFi.conf
    ssh user@172.16.42.1 'sha256sum /tmp/HiFi.conf'   # must be 83260461...
    ssh -t user@172.16.42.1 'sudo install -m644 /tmp/HiFi.conf /usr/share/alsa/ucm2/Motorola/river/HiFi.conf && rm /tmp/HiFi.conf'

Then restart the session's audio services (or log out and in) so they reread UCM:

    ssh user@172.16.42.1 'systemctl --user restart wireplumber pipewire pipewire-pulse'

Only meaningful on river26 or later (the card exists only on test kernels; without the
MCLK2 commit the mics record converter noise). Afterwards update the UCM row in
[../../README.md](../../README.md) with the new sum.

## Undo

Put the installed headphone-only file back:

    scp devices/river/fixes/ucm/usr/share/alsa/ucm2/Motorola/river/HiFi.conf user@172.16.42.1:/tmp/HiFi.conf
    ssh -t user@172.16.42.1 'sudo install -m644 /tmp/HiFi.conf /usr/share/alsa/ucm2/Motorola/river/HiFi.conf && rm /tmp/HiFi.conf'
    ssh user@172.16.42.1 'systemctl --user restart wireplumber pipewire pipewire-pulse'

Remove the whole profile (as for the installed one):
`sudo rm -r /usr/share/alsa/ucm2/Motorola/river /usr/share/alsa/ucm2/conf.d/river`.
