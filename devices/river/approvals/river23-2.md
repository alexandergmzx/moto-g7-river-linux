# Approval sheet: river23, part B (first loudspeaker sound, Alexander watching)

Rule: [README.md](README.md) and the lab's safety rules. Runs only after part A passed, and only while
Alexander is at the desk for the whole session. Kernel: as [river23.md](river23.md).

## 1. What happens

The first sound from the loudspeaker, without protection firmware, in short bursts that start
very quiet and step up only on Alexander's go after each one. Test files (sums in
`artifacts/SHA256SUMS`): `artifacts/river/river23/test-files/spk-997-m20-2s.wav` (997 Hz at
-20 dBFS, 2 s, soft edges) and `hpf-100-200-400-1000-m20.wav` (four tones, -20 dBFS).

## 2. Allowed actions (only these, in order)

1. Boot river23 hands-free; part A's checks; PipeWire and WirePlumber services **and sockets** and
   feedbackd stopped, `fuser /dev/snd` empty; `modprobe snd_soc_cs35l41_i2c`; copy the two tone
   files to `/tmp` (sums checked); 'SLIMBUS_0_RX Audio Mixer MultiMedia1' on.
2. **High-pass check on the headphone output only** (speaker path stays None): the codec's LHPF1
   as high-pass with Motorola's coefficients, left through it and right unfiltered, HPOUT1 at 96;
   play the four-tone file while the PC records. Pass: 1 kHz within 1.5 dB of the reference, 100 Hz
   at least 10 dB down. Then HPOUT1 routing None. If this fails, nothing below runs.
3. Speaker path, each value read back: 'SPK PCM Source' ASP, 'SPK Analog PCM Volume' 0,
   'SPK Digital PCM Volume' 577 (-30 dB); LHPF1 inputs SLIMRX1/2 at 26; 'AIF1TX1 Input 1 Volume' 32;
   'AIF1TX1 Input 1' LHPF1.
4. **Bursts**, one per step, each only after Alexander says go:
   `timeout -k 2 10 aplay -D hw:0,0 /tmp/spk-997-m20-2s.wav` at digital 577, 625, 673, 721, 769,
   817 with analog 0, then analog 1 to 8 one step at a time at digital 817. After each: new dmesg
   lines, the amp's interrupt count, and Alexander's word: clean or not, and whether the back near
   the speaker feels warm. He may stop at any level loud enough; that level is recorded.
5. Optional, his call: up to 2 min of music he provides, converted on the desktop to 48 kHz 16-bit
   stereo with its peak at most -26 dBFS (6 dB under the test tone; sum recorded), at the recorded
   level, high-pass on, the same checks every 30 s.
6. End: 'AIF1TX1 Input 1' None, LHPF1 inputs None, 'SPK Digital PCM Volume' 577, 'SPK Analog PCM
   Volume' 0 (read back; this is what is saved at shutdown); reboot to Nura's kernel;
   `scripts/river-apply-fixes.sh --check`.

## 3. Limits

Only -20 dBFS tones (and the -26 dBFS-peak music). The kernel caps bound the gain, not the signal:
full-scale sound at the caps would be about 20 dB louder than anything tested here, so **the
level recorded in this session is not a daily setting**. A Speaker device for Phosh needs its own
stepped test at higher signal levels first. Battery floor 3.7 V at rest (boost peaks).

## 4. Stop at once (route None, reboot to Nura's kernel, report)

Any cs35l41 `dev_crit` or error ("Amp short", "Over temperature", "VBST", "LBST", "OTP",
"Enable(1) failed"); the amp's interrupt count rising; an `i2c_2` error; distortion, rattle, a pop
louder than the tone, any warmth; an `aplay` hang; battery under 3.7 V; Alexander says stop.

## 5. Not covered

PipeWire, Phosh or UCM for the speaker; signals louder than above; the earpiece; anything else.

## 6. Approval

Approved by Alexander on 2026-12-11 in chat, at the desk, after part A passed: "Music off, do the loudspeaker first". Each burst still waits for his go.
