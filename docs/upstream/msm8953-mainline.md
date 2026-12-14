# msm8953-mainline/linux

The kernel fork Nura builds for every msm8953/sdm632 phone. River touch on the BOE panel
needs a dts change here. Checked 2026-12-10 (UTC).

**AI policy:** barni2000 does not merge AI-assisted work
([PR #258](https://github.com/msm8953-mainline/linux/pull/258), 2026-09-04). Alexander
writes his commits and the PR text himself; this file holds facts and checks only.

## Who and how

| Topic | Fact | Source |
| --- | --- | --- |
| Maintainer | Barnabás Czémán (barni2000) reviews and merges. He also maintains Nura's `soc-qcom-msm8953` and `firmware-qcom-msm8953`. | merged PRs |
| River author | Val Packett (valpackett): river dts commit 09bea351d929, applied from [PR #239](https://github.com/msm8953-mainline/linux/pull/239). That PR stays open (PMI632 charger, cameras: "They should be sent for the list first"). | PR #239 |
| Route | GitHub PRs. No CONTRIBUTING file, no templates; the rules below come from PR comments. | [repo](https://github.com/msm8953-mainline/linux) |
| Branches | Release `<ver>/main` (newest `7.1.3/main`, tag `v7.1.3-r0`, which Nura v26.12 builds). Development `barni2000/<ver>/develop` (`barni2000/7.1.3/develop`, `barni2000/7.3/develop`). Recent PRs went to `7.1.3/main` (#258, #254), `7.0.9/main` (#266, #257) and `barni2000/7.3/develop` (#261, #264, merged). `master` is not used. | branches, PRs |
| Sign-off | Required, real name and email: "you also need to sign your commit, use `git commit -s --amend`" ([PR #243](https://github.com/msm8953-mainline/linux/pull/243)). | PR #243 |
| Title prefixes | Kernel-style subjects. `FROMLIST vN` (posted on a list), `FROMGIT` (in a maintainer tree), `UPSTREAM` (backport), `HACK`/`HACKY` (not upstreamable), `fixup!`/`squash!`, and a prefix naming the source fork for picks from other forks (`SDM845`, `MSM8996`). When barni2000 edits a commit he adds `[note]` and his own sign-off. | commits on `barni2000/7.3/develop`, PR #239 review |
| Drivers | Out-of-tree drivers go to the mailing list first ([PR #257](https://github.com/msm8953-mainline/linux/pull/257)). Panel drivers go to [linux-panel-drivers](https://github.com/msm8953-mainline/linux-panel-drivers). | PR comments |
| dts style | `status` last (barni2000's review on PR #239; also `dts-coding-style.rst`). | PR #239 |
| AI-tagged list picks | FROMLIST/FROMGIT picks of Dmitry Baryshkov's LCDB patches carrying `Assisted-by: LLM` were merged (fe9a070d126f, faa319e166eb via PR #264). | `barni2000/7.3/develop` |

## Facts that matter for the touch fix

| Fact | Source |
| --- | --- |
| River dts at `v7.1.3-r0`: one touch node, `touchscreen@1` `novatek,nt36672a-ts` on `&i2c_3`, IRQ GPIO 65, reset GPIO 64 (`GPIO_ACTIVE_HIGH`), `vcc-supply` `pm8953_l10`, `iovcc-supply` `pm8953_l6`, panel follower, **no `status`** (always enabled). | [sdm632-motorola-river.dts](https://github.com/msm8953-mainline/linux/blob/v7.1.3-r0/arch/arm64/boot/dts/qcom/sdm632-motorola-river.dts) |
| `pm8953_l10` is not always-on; the Novatek node is its only consumer in this dts. Downstream Motorola DT gives neither touch node a supply; `l10` is the SX933x SAR sensor's `cap_vdd-supply`. | check pass; LineageOS `android_kernel_motorola_sdm632`, `sdm632-river-common-overlay.dtsi` |
| lk2nd enables a per-panel touch node by deleting its `status` property, so per-panel nodes must be `status = "disabled"`. Precedent in this tree: `sdm632-xiaomi-onclite.dts` has `touchscreen@14` and `touchscreen@38`, both disabled. | [lk2nd.md](lk2nd.md) |
| Both touch nodes share reset GPIO 64 and IRQ GPIO 65. In panel-follower mode `novatek-nvt-ts` takes the reset GPIO inside its panel-prepared callback and keeps it after a failed read (the device stays bound), so the second driver gets `-EBUSY`. The dtb tested on the phone had Novatek disabled. | check pass, driver source |
| Nura v26.12 ships lk2nd 23.1, which already maps the Tianma-N panel to `novatek,nt36672a-ts` (lk2nd PR #654, 2026-03-04). Disabling the Novatek node only affects phones on lk2nd 22.x. | [lk2nd.md](lk2nd.md) |
| `trivial-touch.yaml` forbids supply and `panel` properties on the Himax node. | [kernel.md](kernel.md) |
| Nura's kernel package builds the tag with no patches; the module is already `=m`. The fix reaches Nura through barni2000's next tag bump. | pmaports v26.12 `linux-postmarketos-qcom-msm8953` |

The node that worked on the phone (`devices/river/fixes/dt/river-himax-hx83112a.dts`, a
decompiled dtb) is evidence, not a patch: the PR must be written against the source dts.
Values the research found correct for a source node: `reg = <0x48>`, IRQ GPIO 65 falling
edge, reset GPIO 64 active-low, `touchscreen-size-x = <1080>`, `touchscreen-size-y = <2270>`,
no supply, `status = "disabled"` last.

## Route the research recommends

One PR, after asking barni2000 two things:

1. Which base branch: `7.1.3/main`, `barni2000/7.1.3/develop` or `barni2000/7.3/develop`.
2. Whether he accepts a FROMLIST pick of Luca Weiss's driver patch, which carries
   `Assisted-by: Gemini`.

Content, in order:

1. Luca's 1/3 (binding) and 2/3 (driver) as `FROMLIST v1` picks, authorship and tags kept.
2. Alexander's commit adding the disabled Himax node.
3. Alexander's separate commit disabling the Novatek node, so it can be dropped on its own.

Mention valpackett (river author). Link the patchwork series and the lk2nd PR.

## Test checklist (on river, before the PR)

- [ ] Kernel from the chosen base branch with the PR's commits; dtb from the PR's dts, not
      the hand-edited one; no `l10` always-on.
- [ ] Boot with lk2nd that has the BOE mapping (local lk2nd build, see [lk2nd.md](lk2nd.md)):
      `touchscreen@48` has no `status` under `/sys/firmware/devicetree/base/`, touch works.
- [ ] Boot with stock lk2nd 23.1 (BOE mapped to `syna,rmi4-i2c`): Himax stays disabled, no
      error beyond missing touch, nothing else breaks.
- [ ] Novatek disabled: no `novatek-nvt-ts` probe in dmesg; no `-EBUSY` on GPIO 64.
- [ ] Touch checks from [kernel.md](kernel.md) (positions, screen off/on, cold boots).
- [ ] Rest of the phone unchanged: display, Wi-Fi, modem, USB networking.
- [ ] `make dtbs_check W=1` on the river dtb: no new warnings; `scripts/checkpatch.pl` on
      Alexander's commits.

## Open questions

- Base branch (above).
- FROMLIST pick with an AI trailer (above).
- Should the Novatek node be disabled? Needs agreement from valpackett and barni2000.
- Does the BOE touch need active power control? (see [kernel.md](kernel.md))
