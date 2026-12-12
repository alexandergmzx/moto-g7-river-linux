# Approval sheet: river26, loudspeaker louder (Alexander at the desk)

Rule: [README.md](README.md) and the lab's safety rules. Runs only while Alexander is at the desk. Kernel:
river26, the daily kernel (no reboot needed). Same path and caps as river23 part B
([river23-2.md](river23-2.md), [log](../logs/2026-12-11-river23-first-sound.txt)): first sound
clean at the caps with a -20 dBFS tone, "pretty dim".

## 1. What is new

Louder **signals** at the **same kernel caps** (SPK Digital 817 = 0 dB, SPK Analog 8 = 8.5 dB,
AIF1TX1 32 = 0 dB; no protection firmware, DSP bypassed). Test files (sums in
`artifacts/SHA256SUMS`): `artifacts/river/river26/test-files/spk-997-m14-2s.wav`, `-m10-`,
`-m06-`, `-m03-` (997 Hz at -14, -10, -6, -3 dBFS, 2 s, 50 ms soft edges, stereo). -3 dBFS is
17 dB more than river23's loudest burst. Not covered: raising the caps (a new kernel).

## 2. Allowed actions (only these, in order)

1. PipeWire and WirePlumber services and sockets, feedbackd, and the self-started PulseAudio
   stopped for this session; no holder of a PCM device. Copy the four files to `/tmp` (sums
   checked). Reads: battery, amp IRQ (TLMM 63), dmesg tail.
2. Route as river23 B3, each value read back: 'SLIMBUS_0_RX Audio Mixer MultiMedia1' on,
   'SPK PCM Source' ASP, 'SPK Analog PCM Volume' 8, 'SPK Digital PCM Volume' 817, 'LHPF1 Mode'
   High-pass, 'LHPF1 Coefficients' 0xf0,0xc4, LHPF1 Input 1/2 SLIMRX1/SLIMRX2 at 26,
   'AIF1TX1 Input 1 Volume' 32, 'AIF1TX1 Input 1' LHPF1.
3. **Bursts**, one per step, each only after Alexander says go:
   `timeout -k 2 10 aplay -D hw:0,0 /tmp/spk-997-m14-2s.wav`, then m10, m06, m03.
   After each: new dmesg lines, the amp's IRQ count, battery, and Alexander's word (clean or not;
   any rattle, buzz or distortion; the back near the speaker warm or not). He may stop at any
   level; the highest clean level is recorded.
4. End: 'AIF1TX1 Input 1' None, LHPF1 inputs None, 'SPK Digital PCM Volume' 577, 'SPK Analog
   PCM Volume' 0 (read back); restart PipeWire, WirePlumber, feedbackd.

## 3. Stop at once (route None, quiet values, report)

Any cs35l41 `dev_crit` or error ("Amp short", "Over temperature", "VBST", "LBST", "OTP",
"Enable(1) failed"); the amp IRQ count rising; an `i2c_2` error; distortion, rattle, a pop
louder than the tone, any warmth; an `aplay` hang; battery under 3.7 V; Alexander says stop.

## 4. Approval

Approved by Alexander on 2026-12-12 in chat, at the desk: "yes, I approve, go" (also the go for burst 1).

## 5. Outcome

All four bursts clean on Alexander's word, no amp error or IRQ, battery 4.10 V ([log](../logs/2026-12-12-river26-speaker.txt)). Step 1 was not done right at first (PipeWire was not stopped: wrong unit names); found when burst 2 reached no output, fixed before burst 2 was played again. The highest tested clean level is -3 dBFS at the caps.
