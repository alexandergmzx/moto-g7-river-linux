# Mainline Linux

Two items: a `Tested-by` on an existing HX83112A series (now), and the river board dts
(later, with its author). Checked 2026-12-10 (UTC) through patchwork, git.kernel.org and
GitHub mirrors. lore.kernel.org answered 403 to automated queries, so on-list replies newer
than the patchwork snapshot are not ruled out: read the thread on lore before replying.

## Who takes what

| Area | People | List / tree |
| --- | --- | --- |
| `himax_hx83112b` driver | Job Noorman (wrote it, MAINTAINERS entry "HIMAX HX83112B TOUCHSCREEN SUPPORT") | linux-input@vger.kernel.org |
| Input subsystem | Dmitry Torokhov (applies input patches) | [dtor/input.git](https://git.kernel.org/pub/scm/linux/kernel/git/dtor/input.git), [linux-input patchwork](https://patchwork.kernel.org/project/linux-input/list/) |
| DT bindings | Rob Herring, Krzysztof Kozlowski, Conor Dooley | devicetree@vger.kernel.org |
| Qualcomm arm64 dts | Bjorn Andersson, Konrad Dybcio; reviewer Abel Vesa | linux-arm-msm@vger.kernel.org, qcom/linux.git |
| Phone community lists | | phone-devel@vger.kernel.org, ~postmarketos/upstreaming@lists.sr.ht (Luca's series Cc'd both) |

Rules that apply:

- [submitting-patches](https://docs.kernel.org/process/submitting-patches.html): DCO
  `Signed-off-by` with a known identity; run `scripts/checkpatch.pl`; carry received
  `Tested-by`/`Reviewed-by` into the next version.
- [DT binding submitting-patches](https://docs.kernel.org/devicetree/bindings/submitting-patches.html):
  binding as its own patch, before the code; dts patches last; every compatible documented;
  `make dt_binding_check`.
- AI: [generated-content](https://docs.kernel.org/process/generated-content.html) (disclose
  tools, affected parts and testing) and
  [coding-assistants](https://docs.kernel.org/process/coding-assistants.html) (only humans add
  `Signed-off-by`). No `Assisted-by:` format is documented and checkpatch flags it as a
  non-standard signature, but posted patches use it (Luca Weiss, Dmitry Baryshkov).
- Mail: plain text, inline, reply-all, no top-posting:
  [email-clients](https://docs.kernel.org/process/email-clients.html).

## 1. Tested-by on Luca Weiss's HX83112A series

### Facts

| Fact | Source |
| --- | --- |
| "Add Himax HX83112A support for Fairphone 4 touchscreen" v1, 3 patches, 2026-08-21. Message-ID `20260821-fp4-hx83112a-v1-0-474941bd8860@fairphone.com`, b4 change-id `20260820-fp4-hx83112a-b3e14819ae14`. | [patchwork cover](https://patchwork.kernel.org/project/linux-input/cover/20260821-fp4-hx83112a-v1-0-474941bd8860@fairphone.com/) |
| 1/3 `dt-bindings: touchscreen: trivial-touch: Add Himax HX83112A`: Acked-by Krzysztof Kozlowski (2026-08-27). 3/3 FP4 dts: Reviewed-by Abel Vesa, David Heidelberg, Konrad Dybcio. 2/3 `Input: himax_hx83112b - Add HX83112A support`: no reply. All three "new"; not in dtor/input `next` or linux-next. | patchwork API, series 1149516 |
| 2/3 uses id `0x83112a`, `himax_check_product_id`, `himax_read_events`: the local 13-line patch equals it minus one thing. It adds an `init` callback that writes `0x9000005c=0` (leave safe mode), resets, sleeps 100 ms, writes `0x1000748c=0xa55aa55a` (touch algorithm on). The init runs at probe only, not at resume. Trailer: `Assisted-by: Gemini:gemini-3.1-pro`. | [patch 2/3](https://patchwork.kernel.org/project/linux-input/patch/20260821-fp4-hx83112a-v1-2-474941bd8860@fairphone.com/) |
| The binding lives in `trivial-touch.yaml` (since 2025-10-21, commit a311c777f298), with `unevaluatedProperties: false`: no `*-supply`, no `panel` property. | [trivial-touch.yaml](https://raw.githubusercontent.com/torvalds/linux/master/Documentation/devicetree/bindings/input/touchscreen/trivial-touch.yaml) |
| The driver has no regulator handling (Felix Kaechele's 2024 regulator patch was dropped in v2). | patchwork 13653767 |
| Henri Ommer's hx83102d v3 (2026-12-01) touches the same driver and enum; Dmitry Mastykin's 2025 himax patches are also unanswered. The driver gets little maintainer attention; expect a rebase. | [Henri v3 2/3](https://patchwork.kernel.org/project/linux-input/patch/20261201195456.12571-3-henri@ommer.net/) |
| Nura's v26.12 kernel config already has `CONFIG_TOUCHSCREEN_HIMAX_HX83112B=m`. | pmaports v26.12 `config-postmarketos-qcom-msm8953.aarch64` line 2593 |

Route: test this series on river and send a `Tested-by`. Do not post the local patch
(`devices/river/fixes/touch/0001-himax-add-hx83112a.patch`): it would compete with Luca's.

### Test checklist (on river)

Setup, all outside this repo (`src/` or a sibling folder):

- [ ] msm8953-mainline `7.1.3/main` (tag `v7.1.3-r0`, what Nura v26.12 runs).
- [ ] `b4 shazam 20260821-fp4-hx83112a-v1-0-474941bd8860@fairphone.com` (b4 not installed yet:
      `pipx install b4`). Patch 3/3 (FP4 dts) may not apply on 7.1.3; dropping it is fine.
- [ ] Build `himax_hx83112b.ko` as in `docs/guides/building-the-touch-module.md` (clang,
      `pahole`, running `/proc/config.gz`).
- [ ] dtb: Novatek `touchscreen@1` disabled, `touchscreen@48` `himax,hx83112a`, IRQ GPIO 65
      falling edge, reset GPIO 64 active-low, **no supply, and `l10` not always-on** (the
      local dtb forces `l10` on; downstream Motorola DT gives the touch node no supply and
      uses `l10` for the SX933x SAR sensor).

Tests:

- [ ] Probe succeeds with Luca's init (dmesg, `/proc/bus/input/devices`).
- [ ] 45-second position test, compared with the earlier result (1,246 positions, X 16..1075,
      Y 586..2253, no `Wrong event checksum`).
- [ ] Multitouch: two fingers reported as two slots.
- [ ] 10 screen off/on cycles: touch still works (the init does not rerun).
- [ ] Suspend/resume, if suspend works on river at all; note if it does not.
- [ ] 5 cold boots.
- [ ] `rmmod` / `insmod` with the screen on.
- [ ] Probe with the screen off: expected to fail with `-ENXIO` (TDDI touch half answers only
      while the panel is on); record what happens.
- [ ] Without `l10` always-on: does touch still work after the panel has been off?
- [ ] Optional: same tests without the init (the local patch) to see whether the init
      changes anything on river.

### Results on river (2026-12-10)

Evidence: [touch log](../../devices/river/logs/2026-12-10-hx83112a-luca-v1.txt). Tested both
as an external module on Nura's kernel (7.1.3-msm8953) and built in-tree on v7.1.3-r0.

| Checklist item | Result |
| --- | --- |
| Probe with Luca's init | Pass: clean probe, IRQ named `hx83112a` |
| 45-second position test | Pass: 52 touch-downs, X 13..1079, Y 5..2267, 0 `SYN_DROPPED` |
| Multitouch, two slots | Pinch gestures work in Firefox (seen by Alexander; no `evtest` capture of the slots) |
| Screen off/on cycles | Pass: about 20 cycles, touch after each (the init does not rerun and is not needed again) |
| Suspend/resume | Pass: 146 s and 55 min of s2idle, touch works after resume |
| 5 cold boots | Pass, 5 of 5 (probe at about 11 s each) |
| `rmmod` / `insmod`, screen on | Pass |
| Probe with the screen off | Fails as expected, but **silently**: no kernel message (the driver core logs `-ENXIO` at debug level only), no deferral, and the device stays unbound after the screen comes on until the module is reloaded |
| Without `l10` always-on | Pass: touch works with `l10` at 0 users, also after the panel has been off |
| Without the init (the local patch) | Worked from 2026-12-09 until the swap; not compared side by side |
| Node properties | `touchscreen-size-x/y` are needed: without them libinput reports "kernel bug: device has min == max on ABS_X" |

Not part of the series, seen on the same phone: the BOE panel driver logs
`SET_DISPLAY_OFF failed: -110` around suspend, and waking needs two Power presses. Analysis
in [open questions](../research/river-open-questions-2026-12-10.md).

### Facts to report

Kept factual; Alexander writes the reply himself (disclosing tool help if any was used in
preparing it):

- Device: Motorola Moto G7 (river), SDM632, BOE 6.24" panel (a replacement screen),
  HX83112A at I2C 0x48, product ID read as `0x83112a`.
- Kernel base: msm8953-mainline v7.1.3-r0 plus patches 1/3 and 2/3.
- Which checklist items passed; anything that failed after screen off/on or suspend.
- Whether the chip also works without the init sequence (data point for Dmitry).

Mechanics:

- Reply-all to "[PATCH 2/3] Input: himax_hx83112b - Add HX83112A support", optionally also
  to the cover; keep every Cc; plain text; inline below the quoted part you refer to.
- Trailer on its own line: `Tested-by: Full Name <email>`. A comment after `#` naming the
  device is common practice (for example `# Motorola Moto G7 (river)`).
- Get the original message as mbox (`b4 mbox <msgid>`) and reply with `In-Reply-To` set;
  b4's web endpoint sends b4-prepared series and was not verified to accept free-form
  replies. Needs a plain-text mail client or `git send-email` with SMTP; none is set up.
- If 2/3 stays unanswered for weeks, a short ping in the same thread is normal. If Luca
  abandons it, ask him before reposting; a repost keeps his authorship and his tags.

## 1b. Other series tested on river (2026-12-10)

Evidence for a possible `Tested-by` or feedback on each; whether and what to send is
Alexander's call. Test kernel: msm8953-mainline v7.1.3-r0 plus the series, clang 18, booted
from RAM ([log](../../devices/river/logs/2026-12-10-river1-testkernel.txt),
[charging and sleep](../../devices/river/logs/2026-12-10-charging-and-sleep.txt)).

| Series | Applied as | What was observed on river (PMI632 on SDM632) |
| --- | --- | --- |
| Konrad Dybcio, PMI632 flash LED v1 (2026-12-02) | 3 of 3, clean | Probes; `white:flash` registers with the dts limits; torch at brightness 255 lights the LED, ITARGET register reads `0x13` = 100 mA, no fault; Phosh's torch toggle works. The smallest step (5 mA) is not visible. Strobe not tested |
| Val Packett, QGauge v1 | 5 of 5; 2/5 with `-C1`; one local backport (`devm_kzalloc_obj` → `devm_kzalloc`) | Probes with `monitored-battery`, `nvmem` and a `batt-therm` io-channel. Voltage matches the ADC within a few mV; current 0 on USB (the charger is disabled, see below) and -250 to -390 mA on battery; temperature 24-31 °C; `charge_full` 3047 mAh read from SDAM; upower and Phosh show the battery. Capacity 78-79 % from the power-on OCV and **unchanged after 55 min of s2idle and an hour on battery**: 0 good-ocv interrupts, 1 fifo-done. `voltage_ocv` returns `ENODATA` after 180 s while capacity keeps using that OCV. Without the io-channel: `thermal_zone: Temperature check failed (-19)` |
| SMB5 v4 (charger) | Binding only; the driver patch needs seven prerequisite commits on 7.1.3 and has no PMI632 entry | Not run. Read-only registers show the PMI632 charger in DISABLE with the enable bit off under Linux |

## 1c. Madera suspend fix, status

Candidate for a first own contribution, separate from FM. Nothing has been sent. The
[fix and its evidence](../../patches/madera/README.md): X03 warned about an unbalanced interrupt
enable, X04 passed two RTC wake cycles on USB power without the warning. Interrupts from the codec
after a resume are not proven yet.

- [x] The host test reproduces the redundant pair and passes the three patched cases.
- [x] On 2026-12-14 Linux master's `irq-madera.c` was the same file as in X03 and v7.1.3-r0 (Git
  blob `b32982c11515`).
- [ ] Look for pending irqchip and Madera patches with the same fix; if one exists, test that first.
- [ ] Review the IRQ core's ordering and the marker's lifetime on a pinned target commit; build with
  and without PM sleep; run checkpatch.
- [ ] Codec interrupts counted awake and after several RTC wakes, with and without the fix, FM
  unloaded. Stop on a warning or a lost event. The plug detection of
  [riverX09](../../devices/river/approvals/riverX09.md) carries this fix and gives such an event: its run
  checks the jack after a suspend. Not booted yet. Wake caused by the codec is recorded only if seen.
- [ ] Alexander decides on a bug report or a patch, checks the maintainers, writes it and signs off.

## 2. River board dts in mainline (later)

| Fact | Source |
| --- | --- |
| River is not in mainline. Mainline sdm632 boards: `fairphone,fp3`, `motorola,ocean`. No river patch on linux-arm-msm. | [qcom.yaml](https://raw.githubusercontent.com/torvalds/linux/master/Documentation/devicetree/bindings/arm/qcom.yaml) |
| River exists only in msm8953-mainline: commit 09bea351d929 by Val Packett, applied by barni2000 from PR #239. | [msm8953-mainline.md](msm8953-mainline.md) |
| Blockers: Barnabás Czémán's SDM632 rpmpd/MSS series is v3, changes requested (2026-10-01); the river panel driver is generated, out of tree, without a schema; the Himax node needs Luca's binding applied (or a declared b4 dependency). | [rpmpd v3](https://patchwork.kernel.org/project/linux-arm-msm/patch/20261002-sdm632-rpmpd-v3-6-95c47d0f26cf@mainlining.org/) |
| Subject precedents: `dt-bindings: arm: qcom: Document Motorola Moto One`, `arm64: dts: qcom: sdm632: Add device tree for Motorola G7 Power`. | mainline git log |

Route: only together with Val Packett, who wrote the dts and stays author or
`Co-developed-by`. A minimal dts modelled on `sdm632-motorola-ocean.dts`
(simple-framebuffer, no generated panel), binding patch first. Checks before sending:
`make dt_binding_check`, `make dtbs_check W=1` (no new warnings), checkpatch,
`b4 prep --auto-to-cc`, `b4 prep --check`, `b4 send --reflect`. The Nura wiki
[Mainlining Guide](https://wiki.nura.eco/wiki/Mainlining_Guide) lists the same b4 steps.

## Open questions

- Is Luca's init harmless on river after the panel powers off and on? Yes: about 20
  off/on cycles and two suspends without rerunning it (2026-12-10).
- Does touch need active power control (regulator) at all? Not on river: it works with
  `l10` unused (2026-12-10). What it does need is the panel to be on at probe; mainline's
  panel-follower mechanism would need a `panel` property, which `trivial-touch.yaml` does
  not allow.
- Does Val Packett plan to upstream river herself?
- Any lore replies after the patchwork snapshot? (not verifiable from here)
