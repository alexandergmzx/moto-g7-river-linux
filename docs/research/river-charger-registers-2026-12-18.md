# River charger registers: watchdog, stop at full, recharge, temperature (2026-12-18)

Desktop notes only. Nothing here touched the phone, and no text here is meant for submission.
They decode the register values recorded on river with public source code. There is no public
PMI632 datasheet behind them: names come from driver headers, and behaviour the headers do not
describe is marked **(inferred)**. "Bark" is the watchdog's first stage, "bite" its second.

## Short answers for the bite test (charging off)

| Question | Answer | Basis |
| --- | --- | --- |
| Bark with `0x1653` = `83` | 16.40 s after arming | measured 2026-12-18 |
| Bark with `0x1653` = `8f` | 129.4 s after the cable returned | measured 2026-12-15 |
| Bite after the bark | about 8 s later with either value | code 3 = "8S" is from a source [Q]; that it counts from the bark is **(inferred)** |
| Bite counted from arming | `83`: about 24.4 to 24.6 s. `8f`: about 137.4 s | **(inferred)** |
| What a bite is documented to do | with `0x1653` bit 7 set, disable charging. No source mentions a phone reset | bit name [R]; comment in [P]; behaviour on two other phones, below |
| Does a pet postpone the bark | after a bark, it starts the next round; a pet before the bark very probably restarts the count | first half: use in [L]; second half **(inferred)**, untested |
| Can a bite be seen with charging off | no documented sign on this chip. A quiet run is not proof that it happened | [R], [D] |

Three points that change the test:

1. **Bit roles in `0x1651`.** Bit 1 starts the timer at plug-in and bit 6 enables the bark
   interrupt [R]. Notes that say the opposite have them swapped. The modules already run on the
   phone use the right roles and set both (`42`), so their results stand.
2. **A bite has probably happened on river already (inferred).** In the second watchdog run
   (2026-12-14, `8f`, control `42`) the cable returned at 70.62 s of uptime and the timer stayed
   on until 219.13 s: 148.5 s, about 11 s past the expected bite. No reset followed, charge
   enable stayed `00` and the short postflight register list was unchanged. The bark was not seen
   in that run because its interrupt was not routed, so the bite is not proven.
3. **A bite may block charging until the cable is pulled.** This is reported for another
   Motorola phone (next section). Plan one cable pull after the test and check that Motorola's
   fastboot charges again.

## Sources

- **[R]** Register names: LineageOS `android_kernel_motorola_sdm632` (the family kernel that
  contains river's files), commit `e098be34e94a`,
  [smb5-reg.h](https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/e098be34e94ab00ad922803492995eef75017d78/drivers/power/supply/qcom/smb5-reg.h).
- **[Q]** Start-up settings, same commit:
  [qpnp-smb5.c](https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/e098be34e94ab00ad922803492995eef75017d78/drivers/power/supply/qcom/qpnp-smb5.c).
- **[L]** Behaviour, same commit:
  [smb5-lib.c](https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/e098be34e94ab00ad922803492995eef75017d78/drivers/power/supply/qcom/smb5-lib.c).
- **[D]** Device trees, same commit:
  [pmi632.dtsi](https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/e098be34e94ab00ad922803492995eef75017d78/arch/arm64/boot/dts/qcom/pmi632.dtsi),
  [sdm632-river-common-overlay.dtsi](https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/e098be34e94ab00ad922803492995eef75017d78/arch/arm64/boot/dts/qcom/sdm632-river-common-overlay.dtsi),
  and the bindings
  [qpnp-smb5.txt](https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/e098be34e94ab00ad922803492995eef75017d78/Documentation/devicetree/bindings/power/supply/qcom/qpnp-smb5.txt),
  [batterydata.txt](https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/e098be34e94ab00ad922803492995eef75017d78/Documentation/devicetree/bindings/batterydata/batterydata.txt).
- **[N]** A later Qualcomm revision of the same driver, commit `a47556e04e2a` (2019-11):
  [smb5-reg.h](https://android.googlesource.com/kernel/msm/+/a47556e04e2a7eb83b2608116b9d9f04057d6202/drivers/power/supply/qcom/smb5-reg.h),
  [qpnp-smb5.c](https://android.googlesource.com/kernel/msm/+/a47556e04e2a7eb83b2608116b9d9f04057d6202/drivers/power/supply/qcom/qpnp-smb5.c).
- **[P]** Qualcomm's driver for the SMB1355 companion charger, which has the same two watchdog
  registers, same commit as [N]:
  [smb1355-charger.c](https://android.googlesource.com/kernel/msm/+/a47556e04e2a7eb83b2608116b9d9f04057d6202/drivers/power/supply/qcom/smb1355-charger.c).
- **[S]** The previous charger generation (SMB2), with more bits named:
  [smb-reg.h](https://github.com/LineageOS/android_kernel_xiaomi_sdm845/blob/lineage-20/drivers/power/supply/qcom/smb-reg.h).
  Its names are hints only; several addresses mean something else on the PMI632.
- **[G]** Binding text of a later kernel, for the snarl codes:
  [qpnp-smb5.txt](https://github.com/LineageOS/android_kernel_google_msm-4.14/blob/lineage-21/Documentation/devicetree/bindings/power/supply/qcom/qpnp-smb5.txt).
- **[X4]** Mainline commit
  [1fba78714201](https://github.com/torvalds/linux/commit/1fba787142011145e1071cee9448b3677fb2323d)
  and its [first pull request](https://github.com/sdm660-mainline/linux/pull/233).
- **[O8]** [A OnePlus 8 pull request](https://github.com/Xo666/mainline-instantnoodle/pull/3).
  It says it was written by an AI agent and not reviewed line by line: weak evidence.

River values come from
[the 2026-12-15 log](../../devices/river/logs/2026-12-15-river29-watchdog-and-pulses.txt),
[the 2026-12-14 log](../../devices/river/logs/2026-12-14-river29-watchdog.txt),
[the 2026-12-10 log](../../devices/river/logs/2026-12-10-charging-and-sleep.txt) and
[the short-bark record](../../devices/river/approvals/river29-watchdog-short.md).

## Watchdog

### `0x1651`, control: river reads `00` (timer off)

| Bit | Name | Known for the PMI632 driver [R]? |
| --- | --- | --- |
| 7 | watchdog triggers AFP | yes. No source explains the effect; every driver read here clears it. Keep 0 |
| 6 | bark interrupt enable | yes |
| 5 | bite interrupt enable | only [S] and [P]. Leave 0 |
| 4:3, 2 | safety-timer behaviour after a watchdog interrupt | only [S] ([P] names bit 2). Leave 0 |
| 1 | timer on at plug-in | yes. On river it also starts at once if USB is already present (measured) |
| 0 | timer on | only [S] and [P]. Leave 0 |

### `0x1653`, times and action: river reads `8f` = `1 000 11 11`

| Bits | Meaning | `8f` | `83` |
| --- | --- | --- | --- |
| 7 | a bite disables charging | 1 | 1 |
| 6:4 | snarl (early notice) time; 0 = 62.5 ms, doubling to 7 = 8 s [G]. Not named in [R], named in [N] | 0 | 0 |
| 3:2 | bark time: 0, 1, 2, 3 = 16, 32, 64, 128 s (formula in [Q], list in [D]) | 128 s | 16 s |
| 1:0 | bite time: 3 = 8 s [Q]. Codes 0 to 2 are not in any source; 1, 2, 4 s would fit the doubling pattern **(inferred)** | 8 s | 8 s |

**Why the bite should count from the bark (inferred).** Downstream always pairs a bite of 8 s with
a bark of at least 16 s, and only pets inside the bark handler. Counted from arming, the bite
would come before every bark and the design would stop charging each time. River's clock
runs 1 to 2.5 % slow against the kernel's, so 8 s should measure as 8.1 to 8.2 s. The
250 ms polling adds up to 0.25 s.

### `0x1643`, pet

Write 1 to bit 0 [R]. The bark handler does exactly this and nothing else to the watchdog [L].
The drivers use the repeated bark as a regular tick for temperature and step-charging checks,
so a pet after a bark must lead to another bark. Nothing found documents a pet before the bark.
It should restart the count, which is the usual meaning of a pet **(inferred)**.

### `0x1610` to `0x1618`, interrupts of this block

Bits, from the PMI632 interrupt list (`misc@1600` in Motorola's `pmi632.dtsi`, lines 452-459,
corrected 2026-12-21): 0 snarl, 1 bark, 2 AICL fail, 3 AICL done (AICL = automatic input
current limit), 4 smb-en, 5 imp-trigger, 6 temperature change, 7 temperature change (smb).
**There is no bite interrupt.** High duty cycle, input current limiting and switcher power OK
are bits 4, 5 and 7 of `0x1110` (`dcdc@1100`, lines 364-371); an earlier version of this note
gave the older chip's names here. On riverX12 `0x1110` read `80` (switcher power OK) on 2026-12-21.

| Register | River | Meaning |
| --- | --- | --- |
| `0x1610` | `08` or `00` | live state: AICL done. It was `08` before the cable cycles and `00` after them |
| `0x1611`, `0x1612`, `0x1613` | `ff`, `ff`, `dc` | edge type; rising allowed on all; falling allowed on bits 2, 3, 4, 6, 7. Bark is rising only |
| `0x1614` | not recorded | write to clear the latch |
| `0x1615` | `00` | write to enable; reads the enable mask. `02` while the bark is routed |
| `0x1616` | not recorded | write to disable |
| `0x1618` | `00` | latched state |

`0x1611` to `0x1618` follow the common Qualcomm layout (`drivers/spmi/spmi-pmic-arb.c`). The bark
is a short pulse: both bark runs that counted an interrupt read live and latched bit 1 as 0.

`0x160c` is the watchdog status on the older chip [S], bit 0 "bark/bite status". The PMI632
header does not define it. It was never read on river. A read-only snapshot of `0x1600` to
`0x160f` before arming, after the bark and after the bite could show an undocumented sign.

## What a bite does

From sources:

- [P] sets `0x1653` bit 7 under the comment "disable charging when watchdog bites".
- [Q], the Motorola kernel, **clears** bit 7 ("disable watchdog bite disable charging") and sets an
  8 s bite. Bark default is 64 s. So Android on river ran with the bite's charge stop off.
- [N], the later Qualcomm revision, **sets** bit 7, also with an 8 s bite.
- No driver read here has code for "a bite happened": no interrupt, status or recovery.
- [X4]: Motorola's bootloader on the Moto X4 (PM660, older generation) leaves the watchdog armed
  with this action. It bites after a few minutes in fastboot. Charging then stays disabled in the
  next boot until a replug. Writing the enable command after `CHGR_CFG2` selects software control
  also brings it back. This is the best public evidence that the bite stops charging.
- [O8], PM8150B, a closer relative: without a working pet, the charger block "resets" about 30 s
  after boot and charging stops. Weak source; which registers changed is not listed.

Inferred for river:

- The bite acts on charging, not on the phone's power-on logic. A phone reset is unlikely; point 2
  above supports that.
- The stop may be a hidden latch rather than a change of `0x1042`. After a bite with charging on,
  `0x1042` may still read `01`. **Battery current, not `0x1042`, is the proof** in the next step.
- If the block really resets, the limits could change. Compare them all, not only the watchdog.

## What can go wrong with charging off

| Risk | What to do |
| --- | --- |
| Charging stays blocked afterwards, also in Motorola's fastboot | Start with a well charged battery. Afterwards: timer off, registers restored, one cable pull of a few seconds. Then confirm fastboot charging by a rise in resting voltage, not only by the screen text |
| The bite resets settings to unknown values | Before and after: `0x1006`, `0x1007`, `0x100d`, `0x1042`, `0x1051`, `0x1060`, `0x1061`, `0x1067`-`0x106b`, `0x1070`, `0x1072`, `0x107d`-`0x107f`, `0x1090`-`0x10a3`, `0x10c0`, `0x110b`, `0x1340`, `0x1362`-`0x1370`, `0x1380`, `0x1650`-`0x1653`. Any difference is a result and a stop |
| Charge enable turns on by itself | Nothing suggests it. Poll `0x1042` and `0x1006`; on a change pull the cable |
| USB input is suspended | The phone runs from the battery; `0x1340` bit 0 or `0x110b` bit 6 shows it. The USB link may drop, so use Wi-Fi |
| The bite leaves no visible sign | Likely. Record "no reset, no change"; do not write "no bite" |
| A wrong bit in `0x1651` | Write `42` only after reading exactly `00`, with readback `42`; restore with `00` |
| The kernel hangs with the timer armed | The bite then acts with charging off; the registers keep the armed values until restored |

Useful windows with `83`: watch for at least 45 s after arming (bark about 16.4 s, bite about
24.5 s). A second bark about 16 s after the bite or after the first bark would show that the timer runs
on by itself. For the pet question: one pet about 10 s after arming. A bark near 26.4 s means the
pet restarts the count; a bark near 16.4 s means it does not.

## Charger state and limits

| Register | River | Decode |
| --- | --- | --- |
| `0x1006` | `47` | bits 2:0 = 7, charging disabled [R]. 0 inhibit, 1 trickle, 2 pre-charge, 3 full-on, 4 taper, 5 terminated, 6 pause. Bit 6 is "soft terminate" on the older chip, not named for this one |
| `0x1007` | `08` | bit 1 battery over-voltage = 0 [R]. Bit 3 has no name |
| `0x1042` | `00` | bit 0, charge enable: off |
| `0x1061` | `14` | 20 x 50 mA = 1000 mA charge current (step in [Q]) |
| `0x1060` | `03` | pre-charge current code 3; the step is not in [Q] |
| `0x1070` | `3c` | 3.60 V + 60 x 10 mV = 4.20 V float |
| `0x1370` | `0a` | 10 x 50 mA = 500 mA input limit |
| `0x1107` | `0a` | effective input limit, 500 mA |
| `0x1340` | `00` | USB input not suspended |
| `0x1380` | `c8` | suspend on input collapse (7), bit 6 "HDC", AICL by ADC (3). Bits 4 and 2 are 0: **automatic input limiting is off at handover**. The Motorola kernel turns bits 4 and 2 on and 7 and 3 off for the PMI632 [Q] |

## Stop at full, inhibit and recharge

| Register | River | Decode |
| --- | --- | --- |
| `0x10c0` | `04` | bit 3 = 0: the stop uses the measured (ADC) current, not the analog comparator [Q] |
| `0x1067`/`68` | `fd65` | upper stop threshold: -667 x 0.1525 mA = **-101.7 mA** (signed; scale 1525/10000 for the PMI632 in [Q]) |
| `0x1069`/`6a` | `0146` | lower stop threshold: 326 x 0.1525 mA = +49.7 mA |
| `0x106b` | `0b` | bits 3:2 = 2: three samples before a recharge [Q]. Bits 1:0 = 3: probably the same for the stop **(inferred)** |
| `0x1051` | `2d` | bit 0: inhibit on. Bits 2:1 = `10`: recharge by battery voltage (`11` would be by percentage) [R]. Bits 5 and 3 have no name for this chip |
| `0x1072` | `01` | inhibit within 100 mV below float [R]: **4.10 V** with a 4.20 V float |
| `0x107d` | `00` | recharge percentage threshold: not set, not used in voltage mode |
| `0x107e`/`7f` | `544a` | recharge voltage: 21578 x 0.194637 mV = **4.1999 V** (scale in `smb5-lib.h`, same commit) |

What this means for a full charge **(inferred)**:

- Negative current means charging. The chip should end a charge when the current falls to about
  0.10 A near 4.20 V. This has never been observed on river.
- A cable plugged in above about 4.10 V should give state 0 (inhibit) and no charging. That fits
  the trial rule to start below 4.10 V.
- **The recharge threshold equals the float voltage.** The battery relaxes below 4.20 V as
  soon as charging stops, so recharge could start again after three samples, over and over. The
  current test driver latches a stop at the first "terminated" reading, which hides this. A driver
  that stays on must set a lower recharge point. Android on river would use a
  percentage instead: Motorola's common overlay sets `qcom,auto-recharge-soc = <99>` (over the
98 of `pmi632.dtsi`), which gives `0x107d` = `fc` and bits 2:1 = `11` (corrected 2026-12-21; this
note said 98 and `f9`).

### The PMI632 workaround for overcharging [L]

- Only the PMI632 gets the flag `CHG_TERMINATION_WA` [Q]. The comment gives the reason: after the
  stop the battery switch may open too slowly when the system needs extra current, "leading to
  unintended charging of battery".
- It starts when the chip reports "terminated" **and** the gauge says 100 %. Five minutes later, it
  stores the gauge's charge count as the reference and keeps checking.
- Above reference + 0.75 % it suspends the USB input and checks again after 1 minute. Below
  reference + 0.50 % it resumes the input and checks every 5 minutes.
- It ends when the cable is pulled or the gauge falls below 100 %.
- It needs a working charge count. Without a trusted gauge, the plain alternative is to turn charge
  enable off at full and restart at a lower voltage. Watch resting voltage for creep either way.

### Motorola's own layer on top [L], [D]

- A periodic software check decides. "Full" needs 100 % on the gauge, a voltage near float and
  a current down to 146 mA (`qcom,iterm-ma`) over several checks in a row. It then votes charging
  **off** and returns to charging at 99 % or less.
- So Android on river stops in software, earlier than the chip's own 0.10 A. The Qualcomm
  workaround is the second line **(inferred)**.

## Temperature limits and safety timer

| Register | River | Decode |
| --- | --- | --- |
| `0x1090` | `00` | hardware reaction to warm and cool battery: all off. Bits 3 to 0: hot/cold voltage, hot/cold current [R]. Bit 4 is "hard limit" on the older chip only [S] |
| `0x1092`, `0x1093` | `0a`, `0a` | current reduction when hot / cold: 10 x 25 mA = 250 mA [Q]; unused while `0x1090` = 0 |
| `0x1094`-`0x1097` | `1bff`, `44c7` | soft hot, soft cold threshold (order in [L]) |
| `0x1098`-`0x109b` | `15aa`, `4aff` | hard hot, hard cold threshold |
| `0x109c`-`0x109f` | `130a`, `55ce` | a wider hot/cold pair; probably the limits behind the "too hot/too cold AFP" bits of `0x100d` **(inferred)** |
| `0x10a0`, `0x10a1`, `0x10a3` | `03`, `01`, `00` | no name found |
| `0x10a2` | `02` | fast-charge safety timer: 768 minutes (name and codes in [N]; 0 to 3 = 192, 384, 768, 1536). Whether it is enabled is not known |

Temperatures **(inferred)**: soft hot `1bff` and both hard values are the same as the example in
`batterydata.txt` [D]. That example changes its limits at 0, 10, 45 and 55 °C. With a 100 kOhm thermistor
(beta 4250, river's battery data), a 100 kOhm pull-up and a full scale of `0x6000`, the codes give:

| Pair | Hot | Cold |
| --- | --- | --- |
| Soft | about 45 °C | about 7 °C |
| Hard | about 53 °C | about 1 °C |
| Widest | about 57 °C | about -14 °C |

The full scale was chosen because it fits that example; it is not from a source. These look like
generic Qualcomm values, not values for river's battery. The hard limits may work even with
`0x1090` = `00`, since the PMI632 header has no enable bit for them, but nothing proves it.

The Motorola kernel writes 0 to `0x1090` bits 5:0 ("Turn Jeita OFF") and handles temperature in software [L].
River's zones end at 0, 10, 15, 45 and 60 °C, with currents of 582 to 3000 mA [D]. **Do not count on hardware temperature protection**,
and do not write `0x1090` to `0x10a3`: these notes are not enough to set them.

## Still open

- Whether the bite happens on river, when, and whether it stops battery current.
- Whether a bite latches until a replug, as on the Moto X4, and whether that affects fastboot.
- Whether a pet before the bark restarts the count; whether the timer repeats without a pet.
- What AFP does (`0x1651` bit 7).
- Whether the chip ends a charge at 0.10 A, and how it behaves with recharge set to 4.20 V.
- Whether the hard temperature limits and the 768-minute timer are active.
