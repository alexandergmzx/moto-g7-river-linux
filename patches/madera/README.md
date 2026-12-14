# River suspend warning in the Madera interrupt driver

**Status on 2026-12-13.** The [River X04 hardware check](../../devices/river/logs/2026-12-13-riverX04-suspend.txt)
passed two idle sleep cycles without the X03 warning. FM refused sleep while active
and played 97.7 MHz through the loudspeaker after wake. The test did not establish codec-triggered wake. This change is independent of the FM receiver patches.

## Evidence

The [X03 desk log](../../devices/river/logs/2026-12-13-riverX03-desk.txt)
shows two different suspend attempts. The FM driver refused the first while
in use. During the second, with the receiver idle, the system woke after
the RTC alarm but reported an unbalanced enable for IRQ 100. In the X03
ARM64 object, the instruction at `madera_suspend_noirq+0x30` calls
`enable_irq`. The next instruction is the logged return address, +0x34.

The warning identifies the call site. It does not by itself establish
whether the IRQ core had already enabled the line. The following path in
the X03 sources explains how that can happen.

1. River wires the CS47L35 interrupt to TLMM GPIO 46. The codec asks for
   DSP IRQ1 wake in `sound/soc/codecs/cs47l35.c`. Regmap propagates wake
   requests to the parent interrupt in `drivers/base/regmap/regmap-irq.c`.
2. Madera disables that line in its regular suspend callback. The Qualcomm
   GPIO chip in `drivers/pinctrl/qcom/pinctrl-msm.c` advertises
   `IRQCHIP_ENABLE_WAKEUP_ON_SUSPEND`.
3. Before device noirq callbacks, `suspend_device_irqs()` runs. For a
   disabled wake line on such a chip, `kernel/irq/pm.c` enables the line
   and records `IRQD_IRQ_ENABLED_ON_SUSPEND`. If the disable depth went
   from one to zero, Madera's next enable triggers the warning.
4. The core restores its disable after device noirq resume. An unmatched
   Madera disable on resume could leave the line disabled after wake.
   The X03 run did not measure this depth or establish a loss of audio.

## Fix and checks

[The patch](0001-balance-wake-irq.patch) checks the core's per-interrupt
marker in both noirq callbacks. If the core owns this pair, Madera skips
both operations. Its ordinary suspend and resume callbacks stay paired.
A pending wake can clear the armed bit, so the test uses the separate
enabled-on-suspend marker. No IRQ number, chip name or FM state is assumed.

The original driver file is identical in msm8953-mainline v7.1.3-r0 and
river-fm-x03. From this repository, with KERNEL pointing at either unmodified
tree, run the following.

```sh
git -C "$KERNEL" apply --check "$PWD/patches/madera/0001-balance-wake-irq.patch"
python3 tests/madera-irq/test_pm.py "$KERNEL"
```

The host regression test applies the patch in a temporary directory and
compiles the actual callbacks with a recorder for their IRQ calls. It
requires the original to exhibit the redundant pair. It checks both
ownership cases and an abort before noirq. It cannot verify that a given
board sets the marker or wakes correctly.

For a new build use a separate worktree based on river-fm-x03. Apply only
this patch or use the local branch `river-madera-pm`. The [X04 test
sheet](../../devices/river/approvals/riverX04.md) describes the hardware checks.
