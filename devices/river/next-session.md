# River: next session with Alexander

Short list for the next hands-on session; the full list is [worklist.md](worklist.md).
Replace this file's contents each time. Written 2026-12-10, after the session
that finished the touch tests and first booted a self-built kernel.

## State of the phone

- Runs Nura's own kernel (`7.1.3-msm8953`), Luca's touch module and the dtb without `l10`
  always-on. No partition was written today.
- Added today, each with its undo in [fixes/README.md](fixes/README.md): no screen lock,
  swipe unlock, automatic login; the test kernel's module folder
  `/usr/lib/modules/7.1.3-river1-g29dc0087d85a/`.
- **The battery does not charge while Linux runs.** To charge:
  `ssh … user@172.16.42.1 'sudo reboot bootloader'`, leave it in Motorola's fastboot
  ("Battery OK (Charging)"), come back with `fastboot reboot`.

## 1. Yours to write

- **Tested-by reply on Luca Weiss's HX83112A series** (kernel list; disclosure per
  [kernel.md](../../docs/upstream/kernel.md)). Evidence:
  [the log](logs/2026-12-10-hx83112a-luca-v1.txt). Everything passes; one finding to mention:
  a probe while the panel is off fails without a message and is never retried.
- **Nura v26.12 test report** for pmaports issue 5102, by 2026-12-13.
- Feedback on the QGauge and PMI632 flash series, if you want to give it: the logs are
  [test kernel](logs/2026-12-10-river1-testkernel.txt) and
  [charging and sleep](logs/2026-12-10-charging-and-sleep.txt). In short: the torch works on
  river; the gauge reads voltage, current and temperature correctly but its percentage never
  moves after boot (no resting sample in 55 min of s2idle).

## 2. Decide: which touch version stays installed

Luca's version is what upstream will carry and it passed. If you agree, the desktop swaps the
artifact names on the desktop (no phone write), updates `artifacts/SHA256SUMS`,
`fixes/README.md` (fix 4) and `device.md`, and `river-apply-fixes.sh --check` then reports
all four fixes present. Details of the swap: the 2026-12-10 day version of this file
(git history).

## 3. No hands needed any more for kernel tests

    ssh … user@172.16.42.1 'sudo reboot bootloader'                      # Motorola fastboot
    fastboot boot artifacts/river/lk2nd-forcefastboot/lk2nd-23.1-forcefastboot-msm8953.img
    fastboot getvar lk2nd:version                                         # 23.1-forcefastboot
    fastboot boot <image from scripts/river-ramboot-image.sh>             # or: fastboot continue

Each boot still needs your yes in chat. Guide: [custom-kernel.md](../../docs/guides/custom-kernel.md).

## 4. Next work, in order of value for daily use

1. **Charger driver.** The SMB5 series applies to 7.1.3 with seven prerequisite commits (all
   in mainline by 7.4-rc1; only applying was tried, not a build) but has no PMI632 entry yet. First test only with the float
   register read back (4.40 V = `0x50`; today the chip holds `0x3c` = 4.20 V) and low current
   limits. Never PR #239's code. Notes:
   [open questions](../../docs/research/river-open-questions-2026-12-10.md).
2. **Sleep.** s2idle costs up to about 7 %/h. The RPM statistics dtb (built, not installed)
   would show whether the SoC ever powers down; see the guarded test in the worklist, Track 5.
3. **Fuel gauge percentage.** Needs driver work (rest detection or charge counting); follow
   the series' v2.
4. **Haptics chip:** the `i2c2` candidate dtb and two single register reads (worklist, Haptics).
5. Flash strobe test; the two-press wake and the panel's `SET_DISPLAY_OFF -110`.



## 6. Installs on the desktop (sudo), when convenient

    sudo apt install dwarves b4 shellcheck git-filter-repo
    pipx install pmbootstrap

`dwarves` gives the test kernel BTF like Nura's; `pmbootstrap` is for building the kernel as
an installable package once the series are worth installing.
