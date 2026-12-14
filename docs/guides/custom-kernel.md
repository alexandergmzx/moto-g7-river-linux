# Custom kernel for river (built, boots from RAM)

Battery percentage, charging state, the torch and later haptics and audio all need kernel
code that Nura v26.12's kernel (msm8953-mainline `v7.1.3-r0`) does not carry. This guide
builds that same kernel with pending upstream series added, on the PC, and starts it from RAM
through lk2nd without writing it to the phone. First booted on 2026-12-10; see the status below.

Background for every series below: [river-subsystems-2026-12-10.md](../research/river-subsystems-2026-12-10.md).
Track: [worklist.md](../../devices/river/worklist.md), Track 1.

## Status (2026-12-10)

| Step | Result |
| --- | --- |
| Patches | Fetched from lore.kernel.org (`/all/<message-id>/t.mbox.gz`; patchwork and lore search refuse scripts) into `src/patches/{qgauge-v1,smb5-v4,pmi632-flash-v1}/`, replies dropped, full threads kept as `thread.mbox` |
| Branch | `src/linux-msm8953`, branch `river-custom` from `v7.1.3-r0`, 14 commits: QGauge 5/5 (2/5 needed `-C1`, a newer Makefile line), PMI632 flash 3/3 clean, Luca's HX83112A binding and driver (ID table by hand), SMB5 binding only, one backport commit (`devm_kzalloc_obj` → `devm_kzalloc`), two local river dts commits. Exported to `src/patches/river-custom-series/` |
| SMB5 driver (2/2) | **Not applied**: 12 of 36 hunks reject; it is based on newer `qcom_smbx` changes in linux-next. Charger stays out until then (and the PMI632 float-voltage rule below applies) |
| Device tree | Unmodified `v7.1.3-r0` reproduces Nura's stock dtb byte for byte (`756cca29…`). The local commits add the battery with the ATL OCV tables, QGauge with its `batt-therm` channel, the flash LED (625 mA flash, 100 mA torch, from Motorola's overlay) and the HX83112A touch node with its size; no `W=1` warnings |
| Kernel | Built with Ubuntu clang 18.1.3 (`LLVM=1`), 5 min 18 s, 818 modules, release `7.1.3-river1-g29dc0087d85a`. Warnings only in two files Nura's tree already has. BTF is off (no `pahole`) |
| Boot | **Boots from RAM** with lk2nd 23.1 `fastboot boot`, twice: into the initramfs debug shell, then into full Nura (Wi-Fi, modem, GPU, touch, no failed units) |
| Results | Fuel gauge: 79 %, voltage, current and temperature, shown by Phosh. Torch: lights at 100 mA, Phosh button works. In-tree HX83112A touch works. [Log](../../devices/river/logs/2026-12-10-river1-testkernel.txt) |
| Files | `artifacts/river/river1/` (kernel, dtb, config, modules, boot image); the modules are also on the phone in `/usr/lib/modules/7.1.3-river1-g29dc0087d85a/` |

## Rules that apply to this track

- **Never boot draft PR #239's `qcom_smbx` PMI632 entry on river.** It programs the float
  voltage in SMB2 encoding, about 4.82 V on the PMI632 instead of 4.4 V. Any charger build
  must use the PMI632 encoding (3.6 V + 10 mV per step) and be checked by reading the
  register back before the battery is left on the charger.
- Leave `pmi632_vib` disabled (river's vibrator is the AW8691 on i2c_2, driven by the local aw8695 port since river27, not the PMIC).
- No kernel package upgrade on the phone until the touch module is rebuilt (fix 4).
- The first boots are RAM-only (`fastboot boot` from lk2nd), never a flash. A flash or a
  package install on the phone needs Alexander's yes, like every other write.

## 1. Tools on the PC (Alexander, needs sudo)

    sudo apt install git clang lld llvm make bc flex bison libssl-dev libelf-dev \
        dwarves python3-venv b4 shellcheck git-filter-repo
    pipx install pmbootstrap        # or: python3 -m venv ~/.venvs/pmb && ~/.venvs/pmb/bin/pip install pmbootstrap

`dwarves` provides `pahole`; the kernel config needs it (see
[building-the-touch-module.md](building-the-touch-module.md)). Nura's kernel was built with
clang 23.1.6; for an image that only replaces the kernel the PC's clang version does not
need to match, but out-of-tree modules (the touch module) must be rebuilt against the new
kernel either way.

Open question: whether pmbootstrap can point at Nura's renamed pmaports and image server
(`gitlab.nura.eco`, `images.nura.eco`) without changes. Check `pmbootstrap init` against a
local clone before relying on it; if it cannot, use route B.

## 2. Sources

    scripts/upstream-clone.sh linux-msm8953     # msm8953-mainline/linux into src/linux-msm8953
    git -C src/linux-msm8953 checkout -b river-custom v7.1.3-r0
    zcat /proc/config.gz > src/config-7.1.3-msm8953     # run on the phone, copy over SSH

Series and message IDs (cover letters; `b4 am <id>` or lore's `t.mbox.gz` gets the thread):

- QGauge v1: `20261112170841.2189322-1-val@packett.cool`
- SMB5 v4: `20260820-submit-qcom-smbx-send-v1-v4-0-818dabb2771e@snyders.xyz`
- PMI632 flash v1: `20261202-topic-pmi632_flash-v1-0-b4a092729377@oss.qualcomm.com`
- HX83112A v1: patchwork series 1149516 (mboxes in `src/patches/hx83112a-v1/`)


| Series | Version | What river gets | Expected trouble |
| --- | --- | --- | --- |
| QGauge fuel gauge, Val Packett | v1, 2026-11-12, 5 patches, changes requested | `qcom_qg` driver, ADC5 100k NTC, `bat_therm` channel, `fuel-gauge@4800` node | v1 needs OCV tables; no coulomb counting; watch for v2 |
| SMB5 for `qcom_smbx`, Robin Snyders | v4, 2026-08-20, 2 patches | SMB5 generation support | No PMI632 entry: a local one with the correct float-voltage encoding is needed |
| PMI632 flash LED, Konrad Dybcio | 2026-12-02 (patchwork 1229749) | Torch and camera flash | Small; probably applies cleanly |
| HX83112A touch, Luca Weiss | v1 (patchwork 1149516) | Touch in-tree, no out-of-tree module | ID-table hunk needs the hand backport already in `src/patches/hx83112a-v1/work/` |

    b4 am -o src/patches/qgauge-v1 <message-id>
    git -C src/linux-msm8953 am ../patches/qgauge-v1/*.mbx

Apply in the order above; commit any hand fixes separately in `src/linux-msm8953` so they can be
listed in the test reports.

## 3. River device tree

Start from `devices/river/fixes/dt/river-himax-hx83112a.dts` (the running touch fix) and add:

- `battery: battery { compatible = "simple-battery"; ... }`: 3000 mAh
  (`charge-full-design-microamp-hours = <3000000>`), 3.4 to 4.4 V,
  `constant-charge-current-max-microamp = <1500000>`, and `ocv-capacity-celsius` plus
  `ocv-capacity-table-N` converted from Motorola's `qg-batterydata-jg30-*.dtsi`
  (6 temperatures × 56 points). Converted with `scripts/jg30-ocv-to-dts.py` (tests:
  `tests/jg30-ocv.sh`) into `devices/river/fixes/dt/river-battery-jg30-{atl,scud}-ocv.dtsi`,
  from the `qcom,pc-temp-v2-lut` (discharge) table of
  github.com/LineageOS/android_kernel_motorola_sdm632, branch `lineage-23.0`,
  `arch/arm64/boot/dts/qcom/qg-batterydata-jg30-{atl,scud}-3000mah.dtsi` (SHA-256 `bff1e882…`
  and `304543b2…`, fetched 2026-12-10). Both profiles have the same 82 kΩ battery ID, so the
  ID resistor cannot tell them apart; the label on the battery (SB18C34004 = ATL,
  SB18C34005 = SCUD) can. Use ATL until the battery is checked.
- `&pmi632_qgauge { monitored-battery = <&battery>; status = "okay"; }`.
- Charger node only once a PMI632 entry with the right encoding exists.
- Flash LED node per Konrad's binding, with river's downstream current limits.

## 4. Build

Route A, pmbootstrap: a local pmaports fork, the kernel package
`device/community/linux-postmarketos-qcom-msm8953` pointed at `src/linux-msm8953`, then
`pmbootstrap build --src=src/linux-msm8953 linux-postmarketos-qcom-msm8953`. This yields an
installable package, which is what a daily phone needs eventually.

Route B, plain cross build (no pmbootstrap, useful first):

    cd src/linux-msm8953
    cp ../config-7.1.3-msm8953 .config
    B=<build folder outside the tree>; mkdir -p $B; cp ../config-7.1.3-msm8953 $B/.config
    scripts/config --file $B/.config -m BATTERY_QCOM_QG -m LEDS_QCOM_FLASH \
        -e LOCALVERSION_AUTO --set-str LOCALVERSION -river1
    export PATH=/usr/bin:$PATH     # this desktop has another ld.lld (ST's) earlier in PATH
    export KBUILD_BUILD_USER=builder KBUILD_BUILD_HOST=host   # else the kernel log names the PC's user and host
    make ARCH=arm64 LLVM=1 O=$B olddefconfig
    make ARCH=arm64 LLVM=1 O=$B -j$(nproc) Image.gz dtbs modules
    make ARCH=arm64 LLVM=1 O=$B INSTALL_MOD_PATH=<empty folder> INSTALL_MOD_STRIP=1 modules_install

This is what was built on 2026-12-10. `CHARGER_QCOM_SMB2` stays off: its series is not applied.
Commit every change before building: with an uncommitted change the version gets `-dirty`
appended, and modules and kernel must carry the same version. `olddefconfig` changes only
options that depend on the compiler version (clang 18 here, 23 at Nura) and drops BTF without
`pahole`.

Kconfig facts at `v7.1.3-r0` (checked 2026-12-10, against the phone's `/proc/config.gz`):

| Symbol | Nura v26.12 | Notes |
| --- | --- | --- |
| `CHARGER_QCOM_SMB2` (`qcom_smbx.c`) | absent | Depends on `MFD_SPMI_PMIC` and `IIO`; the SMB5 series and a PMI632 entry go into this driver |
| `LEDS_QCOM_FLASH` | not set | Matches `qcom,spmi-flash-led`; PMI632 support comes from Konrad's series |
| `LEDS_CLASS_FLASH` | `m` | Already there |
| `QCOM_SPMI_ADC5` | `m` | QGauge's `bat_therm` channel needs the 100k NTC patch from the QGauge series |
| `NVMEM_SPMI_SDAM` | `m` | QGauge stores learned data in SDAM |
| `INPUT_PM8XXX_VIBRATOR` | `m` | Keep river's `pmi632_vib` node disabled |
| `INPUT_AW86927` | not set | Not river's chip (AW8691); no AW869x driver in this tree |
| QGauge driver | absent | Symbol name comes with Val Packett's series; `LOCALVERSION` is `-msm8953` today |

Set `LOCALVERSION` so the new kernel cannot be confused with Nura's (`-river1`); its
modules then install to their own `/lib/modules/` folder and leave Nura's alone.

Since 2026-12-11 one command does all of it: `scripts/river-build-test-kernel.sh <worktree>
-riverNN <out-dir> [--blacklist mod,...] [-- <scripts/config args>]` builds from Nura's config,
installs stripped modules, packs the root-owned module archive and makes the RAM boot image
from the copy of the phone's initramfs in `artifacts/river/nura/` (checked against its sum).
Rebuilding river12 with it gave a byte-identical device tree and configuration.

## 5. Boot from RAM (verified 2026-12-10)

lk2nd starts an Android boot image from RAM with `fastboot boot`; no partition is written.
`scripts/river-ramboot-image.sh` builds the image and checks it:

    ssh … user@172.16.42.1 'cat /boot/initramfs' > <copy>      # read-only
    scripts/river-ramboot-image.sh --build $B --modules <modules_install folder> \
        --initramfs <copy> --cmdline "$(ssh … user@172.16.42.1 cat /proc/cmdline)" --out <folder>

What lk2nd 23.1 needs, from its source and confirmed on the phone:

| Point | Requirement |
| --- | --- |
| Format | Boot image header version 0, page size 2048. The header's load addresses are ignored |
| Device tree | Appended directly after the gzip stream (`cat Image.gz river.dtb`). An uncompressed `Image` with an appended dtb is not found. lk2nd applies its usual changes to it (memory, panel, serial, MAC) |
| Command line | Passed through unchanged; only the first 511 bytes are read |
| Initramfs | Nura's own, with a second zstd cpio appended that holds the new kernel's copies of the modules it loads. They must sit under `usr/lib/modules/<version>/`: `lib` is a symlink there, and an archive with a real `lib/` folder would replace it and leave `init` without its libraries |
| Modules on the phone | For a full system, copy the module folder to `/usr/lib/modules/<version>/` first (needs a yes; a new folder, removed with one `rm -r`). Without it only the initramfs modules load: no Wi-Fi, modem or GPU |

Steps, each write or boot with Alexander's yes:

1. Reach lk2nd's fastboot. Without keys (verified 2026-12-10): `sudo reboot bootloader` on the
   phone stops in Motorola's fastboot; from there
   `fastboot boot artifacts/river/lk2nd-forcefastboot/lk2nd-23.1-forcefastboot-msm8953.img`
   starts an lk2nd from RAM that always stops in its fastboot (built from tag 23.1 with
   `make TOOLCHAIN_PREFIX=arm-none-eabi- LK2ND_FORCE_FASTBOOT=1 LK2ND_QCDTBS= lk2nd-msm8953`;
   Nura's own `lk2nd.img` started this way boots straight on). `fastboot continue` there
   boots the installed system. With keys: restart and press Volume Down only once the screen
   lights up. Either way `fastboot getvar lk2nd:version` must answer `23.1…`; if
   `getvar version-bootloader` says `MBM-…` it is still Motorola's fastboot.
2. Release every key (the initramfs reads Volume Down as "debug shell", Volume Up as "halt").
3. `fastboot boot <image>`. SSH answers after about 25 s.
4. First boot of a new build: `--debug-shell` and `--blacklist` for the drivers under test.
   The boot stops before the root filesystem is touched; `telnet 172.16.42.1`, load the
   drivers one at a time with `modprobe`, then `pmos_continue_boot` or `reboot -f`.
5. Back to the installed system: any restart boots the default entry (river29 since
   2026-12-12; river26 second, Nura's own kernel third). `panic=10` is always on the
   command line, so a panic restarts by itself; a silent hang needs Power held for 10 to 15 s.

A full boot does write to the root filesystem like any boot (fsck, journal, state). Take a
file backup first (`devices/river/device.md`, Backups).

Ubuntu's `mkbootimg` package fails with `No module named 'gki'`; the script supplies an empty
stand-in, since that module only signs GKI images.

## 6. Tests

Per series, from the research notes: `upower -d` and the Phosh percentage, charge and
discharge state, temperature plausible, capacity after a screen-off rest; torch on and off
from the quick settings; then a reboot back into Nura's own kernel to confirm nothing on
disk changed. Results go to `devices/river/logs/` and the worklist; `Tested-by` replies are
written by Alexander.

## Naming

Test kernels were numbered river1 to river32. From 2026-12-12 the series continues as riverX01,
riverX02, riverX03 and so on, with two digits (localversion `-riverX01`, branch `river-testX01`,
folders `artifacts/river/riverX01/`, sheets `devices/river/approvals/riverX01.md`). There is no river33.
