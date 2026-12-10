# lk2nd

The bootloader on river's `boot_a`. It picks the kernel touch node per panel, and maps
river's BOE panel to the wrong controller. Checked 2026-12-10 (UTC).

**AI policy:** no written rule. A PR disclosing AI assistance with an
`Assisted-by` trailer was merged by TravMurav on 2026-12-09
([PR #787](https://github.com/msm8916-mainline/lk2nd/pull/787)). Disclose any help and sign
off yourself.

## Who and how

| Topic | Fact | Source |
| --- | --- | --- |
| Repo | [msm8916-mainline/lk2nd](https://github.com/msm8916-mainline/lk2nd), PRs against `main` | |
| Merges | TravMurav | merged PRs |
| River entries | Val Packett, commit 30cf524ea7 "dts: msm8953: add panels and some touchscreens for sdm632 motos" (PR #654, merged 2026-03-04): "Will need more community testing with various regional variants to match all the touchscreens to the panels." | commit message |
| Rules | No CONTRIBUTING file, no PR template; `.github/` holds only CI. Contact: `#lk2nd:postmarketos.org` (Matrix), `#lk2nd` on irc.oftc.net. | [README](https://github.com/msm8916-mainline/lk2nd/blob/main/README.md) |
| Titles | `dts: msm8953: <device>: <summary>` for device-tree changes (e.g. `dts: msm8953: xiaomi-onclite: add touch selection`); `lk2nd: device: ...` for C code under `lk2nd/device`. | commit log |
| Sign-off | Used, not required: one of the last 12 msm8953 dts commits has one. | commit log |
| CI | GitHub Actions on every PR: builds all platforms with `LKLE_CFLAGS=-Werror`, arm-none-eabi-gcc 15.3.Rel1, fails if `lk2nd.img` exceeds 512 KiB. | [lk2nd.yml](https://github.com/msm8916-mainline/lk2nd/blob/main/.github/workflows/lk2nd.yml) |
| Local build | `make TOOLCHAIN_PREFIX=arm-none-eabi- lk2nd-msm8953` | `Documentation/building.md` |

## Facts that matter for the fix

| Fact | Source |
| --- | --- |
| River entry: node `motorola-river` in `lk2nd/device/dts/msm8953/sdm632-mtp-3.dts` (`lk2nd,match-device = "river"`, `lk2nd,dtb-files = "sdm632-motorola-river"`). | [sdm632-mtp-3.dts](https://github.com/msm8916-mainline/lk2nd/blob/main/lk2nd/device/dts/msm8953/sdm632-mtp-3.dts) lines 95-117 |
| Panel mappings: `qcom,mdss_dsi_mot_boe_624_1080p_vid_v0` → `motorola,river-624-boe`, `touchscreen-compatible = "syna,rmi4-i2c"` `/* UNTESTED */`; tianma_624 → `syna,rmi4-i2c` (UNTESTED); tianma_n → `novatek,nt36672a-ts` (TESTED); tianma_h → `himax,hx83112b` (UNTESTED). | same |
| River's panel, as lk2nd reports it: `qcom,mdss_dsi_mot_boe_624_1080p_vid_v0`. Its touch controller answered at 0x48 with product ID `0x83112a`. | [device.md](../../devices/river/device.md), [fix 4](../../devices/river/fixes/README.md) |
| How the mapping works (`lk2nd/device/panel.c`): lk2nd finds the first kernel DT node whose `compatible` equals `touchscreen-compatible` and deletes its `status` property. No match: boot continues silently. Match without `status`: prints a WARNING. The property is not documented in `Documentation/dt-bindings.md`. | [panel.c](https://github.com/msm8916-mainline/lk2nd/blob/main/lk2nd/device/panel.c) |
| No kernel tree has a `himax,hx83112a` touch compatible yet; Luca Weiss's acked binding adds exactly that name. Until a kernel dts has a disabled node with it, the lk2nd change does nothing (and harms nothing). | [kernel.md](kernel.md) |
| Downstream Motorola source (LineageOS `android_kernel_motorola_sdm632`) has `himax-ts@48` (`himax,hxcommon`, reset 64, IRQ 65). Its BOE and Tianma-H panel init sequences begin with the HX83112A command `b9 83 11 2a` (researcher's reading; the bytes were not re-checked). The "syna" part downstream is Synaptics TCM at 0x20, not RMI4. | [BOE panel dtsi](https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-21/arch/arm64/boot/dts/qcom/dsi-panel-mot-boe-624-1080p-vid-common.dtsi) |
| This phone's screen is a replacement part. | device.md |
| Users get an lk2nd fix only after an lk2nd release, a pmaports `lk2nd-msm8953` upgrade, and a reflash of `boot`. Whether Nura reflashes lk2nd on upgrade: not verified. | |

## Route the research recommends

One PR to `main` changing only the BOE entry's `touchscreen-compatible` to
`himax,hx83112a` and its comment to TESTED. Leave tianma_624 and tianma_h alone (untested
here; tianma_h is probably HX83112A too, per the downstream init bytes). Opening it before
the msm8953-mainline PR is harmless; ask for the merge after the kernel node lands. Link
the two PRs. Evidence to give: panel string, product ID `0x83112a` read at 0x48, the
downstream source, and that the screen is a replacement.

Optional, separate: document `touchscreen-compatible` under "Panel selection" in
`Documentation/dt-bindings.md`.

## Test checklist (on river)

- [ ] Build: `make TOOLCHAIN_PREFIX=arm-none-eabi- lk2nd-msm8953` with
      `LKLE_CFLAGS=-Werror`; `lk2nd.img` ≤ 512 KiB. Record its SHA-256 in `artifacts/SHA256SUMS`.
- [ ] Installing it writes `boot_a` from Motorola fastboot, as in step 3 of
      `docs/guides/flashing-river.md`: show the exact command and get Alexander's yes. Known-good
      copy to restore: `images/river/20261207-1652-nura-v26.12-phosh-qcom-msm8953-lk2nd.img`
      (SHA-256 `111a7ade…` in `images/SHA256SUMS`), or `lk2nd.img` in
      `backups/river/2026-12-10-fetch`. Not `boot_a.img` from that backup: it holds only
      the empty part after lk2nd.
- [ ] lk2nd log/fastboot still reports `lk2nd:device river` and the BOE panel.
- [ ] Kernel with the disabled `himax,hx83112a` node: after boot, `touchscreen@48` has no
      `status` under `/sys/firmware/devicetree/base/`; touch works without the hand-edited dtb.
- [ ] Kernel without such a node (stock v26.12): boots normally, no hang.
- [ ] Volume Down to lk2nd fastboot still works.

## Open questions

- Is the Tianma-H mapping (`himax,hx83112b`) also wrong? Nobody here has that panel.
- Does a genuine (non-replacement) BOE river use the same controller? The downstream
  source suggests yes.
