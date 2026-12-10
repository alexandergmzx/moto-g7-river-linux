# Custom kernel for river (sources ready, not yet built for arm64)

Battery percentage, charging state, the torch and later haptics and audio all need kernel
code that Nura v26.12's kernel (msm8953-mainline `v7.1.3-r0`) does not carry. This guide
sets up a build of that same kernel with pending upstream series added, on the PC. Nothing
here has been booted yet; see the status below.

Background for every series below: [river-subsystems-2026-12-10.md](../research/river-subsystems-2026-12-10.md).
Track: [worklist.md](../../devices/river/worklist.md), Track 1.

## Status (2026-12-10, night)

Done on the desktop, no phone involved:

| Step | Result |
| --- | --- |
| Patches | Fetched from lore.kernel.org (`/all/<message-id>/t.mbox.gz`; patchwork and lore search refuse scripts) into `src/patches/{qgauge-v1,smb5-v4,pmi632-flash-v1}/`, replies dropped, full threads kept as `thread.mbox` |
| Branch | `src/linux-msm8953`, branch `river-custom` from `v7.1.3-r0`: QGauge 5/5 (2/5 needed `-C1`, a newer Makefile line), PMI632 flash 3/3 clean, Luca's HX83112A binding and driver (ID table by hand), SMB5 binding only, one backport commit, one local river dts commit. Exported to `src/patches/river-custom-series/` |
| SMB5 driver (2/2) | **Not applied**: 12 of 36 hunks reject; it is based on newer `qcom_smbx` changes in linux-next. Needs those prerequisites first. Charger stays out until then (and the PMI632 float-voltage rule above applies) |
| Compile test | x86 `COMPILE_TEST`, gcc, `W=1`: `qcom_qg`, `qcom-spmi-adc5`, `leds-qcom-flash`, `himax_hx83112b` build with no warnings after one backport (`devm_kzalloc_obj` → `devm_kzalloc`) |
| Device tree | `make ARCH=arm64 qcom/sdm632-motorola-river.dtb` works with the host tools; unmodified `v7.1.3-r0` reproduces Nura's stock dtb byte for byte (`756cca29…`). With the local commit (battery + OCV, QGauge, flash LED at 625 mA flash / 100 mA torch from Motorola's overlay, HX83112A touch) it builds with no `W=1` warnings |
| Full arm64 kernel | Not built: needs a cross compiler. The kernel.org gcc 16.2 aarch64 build was downloaded and verified against kernel.org's `sha256sums.asc`, but running it was not allowed in the unattended session; the alternative is the `clang lld llvm` install in section 1 |

## Rules that apply to this track

- **Never boot draft PR #239's `qcom_smbx` PMI632 entry on river.** It programs the float
  voltage in SMB2 encoding, about 4.82 V on the PMI632 instead of 4.4 V. Any charger build
  must use the PMI632 encoding (3.6 V + 10 mV per step) and be checked by reading the
  register back before the battery is left on the charger.
- Leave `pmi632_vib` disabled (river's vibrator is an AW8691 or a DRV2624 on i2c_2, not the PMIC).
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
    scripts/config -m CHARGER_QCOM_SMB2 -m LEDS_QCOM_FLASH   # plus the QGauge symbol from its series
    scripts/config -e LOCALVERSION_AUTO --set-str LOCALVERSION -river1
    make ARCH=arm64 LLVM=1 olddefconfig
    make ARCH=arm64 LLVM=1 -j32 Image.gz dtbs modules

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

## 5. First boot: RAM only

lk2nd can boot an Android boot image from RAM with `fastboot boot`; nothing is written. Build
one from `Image.gz`, the river dtb and Nura's current initramfs (copied from the phone's
`/boot`), with the same command line as the running system (`/proc/cmdline`). The modules
must be reachable: either copied to the phone under the new version first (a write on the
phone, needs a yes) or built in (`=y`) for the drivers under test.

Still unknown: whether lk2nd 23.1 on river accepts `fastboot boot` with an appended dtb and
which header version it wants; try it with an unchanged kernel first.

## 6. Tests

Per series, from the research notes: `upower -d` and the Phosh percentage, charge and
discharge state, temperature plausible, capacity after a screen-off rest; torch on and off
from the quick settings; then a reboot back into Nura's own kernel to confirm nothing on
disk changed. Results go to `devices/river/logs/` and the worklist; `Tested-by` replies are
written by Alexander.
