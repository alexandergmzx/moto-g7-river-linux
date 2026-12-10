# River: next session with Alexander

Short list for the next hands-on session; the full list is [worklist.md](worklist.md).
Replace this file's contents each time. Written 2026-12-10, after the session
that finished the touch tests and first booted a self-built kernel.

## State of the phone

- Runs Nura's own kernel (`7.1.3-msm8953`), Luca's touch module and the dtb without `l10`
  always-on. No partition was written today.
- Battery: charged in Motorola's fastboot to its limit there, 4.09 V at rest (about 80 % of
  the cell's design capacity), 2026-12-10 time.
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

## 2. Touch version: decided

Luca's version stays (2026-12-10). The artifact names are swapped and
`scripts/river-apply-fixes.sh --check` reports all four fixes present.

## 3. No hands needed any more for kernel tests

    ssh … user@172.16.42.1 'sudo reboot bootloader'                      # Motorola fastboot
    fastboot boot artifacts/river/lk2nd-forcefastboot/lk2nd-23.1-forcefastboot-msm8953.img
    fastboot getvar lk2nd:version                                         # 23.1-forcefastboot
    fastboot boot <image from scripts/river-ramboot-image.sh>             # or: fastboot continue

Each boot still needs your yes in chat. Guide: [custom-kernel.md](../../docs/guides/custom-kernel.md).

## 4. Ready to test, from RAM, no keys (each boot and each module load needs your yes)

Three test kernels are built; files and sums under `artifacts/river/`. None is installed.

| Kernel | Carries | First thing to do with it |
| --- | --- | --- |
| `river2` (`7.1.3-river2-g97ba6d713a47`) | The charger driver | **Read the one-page [charger-approval.md](../../docs/guides/charger-approval.md)** (full plan: [charger-first-test.md](../../docs/guides/charger-first-test.md)) and decide. Then the supervised 10-minute test: pre-flight reads, load armed, confirmation loop on the phone, unload, check that Motorola's fastboot still charges. You at the desk the whole time |
| `river3` (`7.1.3-river3-g0c16db04294b`) | Sleep statistics node (module blacklisted), fuel gauge with a follow-the-current mode (off by default), `i2c_2` enabled with no devices | See the list below |
| `river4` (`7.1.3-river4-gcb94847aa2f7`) | `river3` plus PMI632 GPIO 8 driven high (releases the haptics chip's reset; Motorola's kernel does the same) | Copy its module folder, boot it, then two single reads: `sudo i2cget -y 0 0x5b 0x00` (AW8691 answers `0x91`) and, only if that fails, `0x5a`. Nothing vibrates without a play command. The pin setting may survive a warm reboot; a power-off clears it (unverified) |
| `river5` (`7.1.3-river5-g0c385c45be9a`) | Nura's tree plus `spi_7` (GPIO 135-138) enabled with no device on it, nothing else new | Settles whether Linux may use that bus (Motorola lists the pins as TrustZone, its own tree uses them from Linux). Pass: `dmesg` shows `7af7000.spi` and the phone stays up. Fail: a reset at boot, after which the phone comes back on Nura's kernel by itself. Watch the screen: a secure fault may leave no log. Only after it passes: the codec ID read (research notes) |
| `river7` (`7.1.3-river7-g7ef15a8cc294`) | Nura's tree plus only the touch driver as a panel follower (second round, reviewed) | Screen on first: touch works after boot and after a module reload; then reload with the screen off and turn it on (the case that failed today); off/on cycles; one suspend; one cold boot with an off/on afterwards. Procedure in the [prototypes notes](../../docs/research/river-prototypes-2026-12-10.md), second round |
| `river8` (`7.1.3-river8-g8f07a824dc95`) | `river4` plus the gauge's second round (follow-the-current off by default) | For daily testing with a moving battery percentage: load the gauge with `follow_current=1`. Near empty it now holds 3 % while the load-corrected voltage is above 3.55 V and reads 0 % only below 3.40 V |
| `river1` | What ran on 2026-12-10 | Reference |

With `river3`, in this order, all reads unless marked:

1. **Real sleep current** (the key open number): unplugged, note the CPU idle counters
   (`/sys/devices/system/cpu/cpu*/cpuidle/state*/{name,usage,time}`) and `/proc/interrupts`,
   suspend 5 minutes, wake, and at once read the gauge's current FIFO (`0x48a0`-`0x48af`, one
   register per read) and the counters again. The PMIC samples while the SoC sleeps, so this is
   the sleep current itself, not an estimate from voltages.
2. **Sleep statistics:** `sudo modprobe qcom_stats` (a load: needs the yes). It reads RPM memory
   at an address that is right on sibling chips and unconfirmed here; if the phone resets it
   comes back on Nura's kernel. Then `/sys/kernel/debug/qcom_stats/*`: the file names must be
   sleep-mode names (`vmin`, `vlow` or `xosd`) and the counts say whether the SoC ever powers down.
3. **Haptics chip:** `ls /sys/bus/i2c/devices` for the new bus number, then two single reads,
   `sudo i2cget -y <bus> 0x5a 0x00` and `sudo i2cget -y <bus> 0x5b 0x00` (AW8691 answers 0x91;
   no answer can also mean "held in reset"). No bus scan.
4. **Gauge following the current:** reload the gauge with `follow_current=1` (a load: needs
   the yes) and compare its percentage with the voltage table over 30 minutes on battery and
   across a suspend. With it on the percentage can reach 0-2 % and make the system power off.
5. Flash strobe test; the two-press wake and the panel's `SET_DISPLAY_OFF -110`.

| `river6` (`7.1.3-river6-g8d408a88a564`) is also built: the SLIMbus controller alone, the ADSP
held back at boot and started by hand after the controller. Procedure and pass criteria:
[slimbus-first-test.md](../../docs/guides/slimbus-first-test.md). Independent of `river5`'s spi_7 test.

Not in a kernel yet: the touch driver waiting for the panel (branch `river-touch2`, second
round reviewed: safe to try with its plan). It changes behaviour as soon as it is present, so
it gets its own test, loaded first with the screen on. The gauge's second round
(`river-gauge2`: stale samples, locking, near-empty rules that cannot power the phone off
early) would replace `river-gauge` in the next test kernel.
Reviews of all four: [prototypes and reviews](../../docs/research/river-prototypes-2026-12-10.md).



## 6. Installs on the desktop (sudo), when convenient

    sudo apt install dwarves b4 shellcheck git-filter-repo
    pipx install pmbootstrap

`dwarves` gives the test kernel BTF like Nura's; `pmbootstrap` is for building the kernel as
an installable package once the series are worth installing.
