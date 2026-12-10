# Nura pmaports (and msm-firmware-loader)

Nura's package repository. Three river fixes end up here: rmtfs slot and tqftpserv files
(details in [rmtfs-tqftpserv.md](rmtfs-tqftpserv.md)) and the Wi-Fi NV file (below).
Touch needs no pmaports change. Checked 2026-12-10 (UTC).

**AI policy:** Nura forbids contributions "fully or in part created by generative AI
tools" and recommending such tools to community members
([policy](https://docs.nura.eco/policies-and-processes/development/ai-policy.html); the MR
template links it). Alexander writes every change, commit message, MR and issue himself.
This file holds facts, links and checks; it holds no code or text for Nura.

## Who and how

| Topic | Fact | Source |
| --- | --- | --- |
| Account | Register on gitlab.nura.eco; an admin approves, "typically ... about a day". | [GitLab docs](https://docs.nura.eco/policies-and-processes/development/gitlab.html) |
| Maintainers | `soc-qcom-msm8953`, `firmware-qcom-msm8953`: Barnabas Czeman (barni2000), co-maintainer Victor Pavlov (vipaoL). Approval by any one package maintainer. Device-specific MRs the team cannot test need the device maintainer's confirmation. | APKBUILD headers; [approval rules](https://docs.nura.eco/pmaports/main/merge-requests/approval-rules.html) |
| msm-firmware-loader | Separate repo [nura/msm-firmware-loader](https://gitlab.nura.eco/nura/msm-firmware-loader), branch `main`, maintainer TravMurav. Only CI job: shellcheck. Tags 1.10.0 (pmaports main), 1.9.0 (v26.12). | `maintainers.txt`, `.gitlab-ci.yml` |
| MR settings | MR to `main`. CI fails if "Squash commits" is on or "Allow commits from members who can merge" is off; unprotect the fork branch if needed. | `ci-common/check_mr_settings.py` |
| Commit titles | Alpine style without the `device/` prefix: `soc-qcom-msm8953: ...`, `manufacturer-codename: ...` for device-only changes. One commit per aport and per kind of change. No `(MR NNN)`: the merge bot adds a `Part-of:` line. | [commit style](https://docs.nura.eco/pmaports/main/merge-requests/commitstyle.html) |
| Versions | Every changed package must bump its version. For these two packages: bump `pkgver`, keep `pkgrel=0`. Current main: `soc-qcom-msm8953` 22, `firmware-qcom-msm8953` 5. | [packaging](https://docs.nura.eco/pmaports/main/packaging.html) |
| CI | shellcheck-grep, editor-config, pytest (testcases, version check), apkbuild-lint (may fail), verify-checksums, mr-settings, build of changed packages. New shell files are shellchecked only if listed in `.ci/shellcheck.sh`. Tags like `[ci:skip-build]` in the last commit change CI. | `.gitlab-ci.yml`; [CI tags](https://docs.nura.eco/pmaports/main/ci/ci-tags.html) |
| Local | `pmbootstrap checksum <pkg>`, `pmbootstrap build --arch aarch64 <pkg>`, `pmbootstrap ci`, `pmbootstrap sideload`. | [pmbootstrap usage](https://docs.nura.eco/pmbootstrap/main/usage.html) |
| Stable | Fixes go to `main` first; ask for the `backport-to-v26.12` label; backports use `git cherry-pick -x`. | [stable branches](https://docs.nura.eco/pmaports/main/merge-requests/stable-branches.html) |
| File paths | Package files under `/usr`; avoid `/etc`, `/var`; `/tmp` and `/lib` forbidden. | [filesystem hierarchy](https://docs.nura.eco/pmaports/main/packaging/filesystem-hierarchy.html) |
| systemd files | Ship in `*-systemd` subpackages (e.g. soc-qcom's `modem_systemd`); drop-ins under `/usr/lib/systemd/system/<unit>.d/`. `soc-qcom-msm8953` has no systemd subpackage yet. | soc-qcom APKBUILD |
| Existing issues | None found about river Wi-Fi, modem or touch (GitLab code search needs login; not exhaustive). | issue search |

## Wi-Fi: WCNSS NV file

Local fix 1 copies `vendor_a/etc/wifi/WCNSS_qcom_wlan_nv.bin` (the base file, not the
Argentina/Brazil/India variants) to `/lib/firmware/qcom/msm8953/motorola/river/`.

| Fact | Source |
| --- | --- |
| `firmware-qcom-msm8953` ships NV files for Motorola ali, potter, ocean (MR 6041) and Xiaomi oxygen, pulled from third-party git repos pinned by commit, installed to `/usr/lib/firmware/qcom/msm8953/<vendor>/<device>/`. No river entry on main or v26.12. | [APKBUILD](https://gitlab.nura.eco/nura/pmaports/-/blob/main/device/community/firmware-qcom-msm8953/APKBUILD) |
| `license="proprietary"`; the ali source repo has no licence or README. No redistribution permission found. | GitHub API |
| Firmware policy, in order: linux-firmware, a pmaports package, loading from a partition with msm-firmware-loader. Partition loading is "reasonable" for unit- or region-specific files. | [firmware packages](https://docs.nura.eco/pmaports/main/packaging/firmware-packages.html) |
| msm-firmware-loader links the NV file only from `persist`. It already mounts `vendor$(slot)` (slot from `qbootctl -a`) and uses it for hexagonrpc since 1.9.0. 1.10.0 links all DT `firmware-name` folders and skips existing targets; 1.9.0 links only the first `firmware-name` folder and has no target-exists check. | [msm-firmware-loader.sh](https://gitlab.nura.eco/nura/msm-firmware-loader/-/blob/main/msm-firmware-loader.sh) |
| Earlier loader MRs: !5 (NV from persist) merged; !6 (vendor firmware) was closed by its author after barni2000 commented "not too generic for all msm8953 devices"; [!12](https://gitlab.nura.eco/nura/msm-firmware-loader/-/merge_requests/12) (NV from system) closed after maintainers objected to relying on Android partitions (pmaports#2677; quotes not re-verified). | MR pages |

Two routes; **ask barni2000/vipaoL (and TravMurav for B) before writing anything**:

| | A: package the file | B: loader fallback |
| --- | --- | --- |
| Where | `firmware-qcom-msm8953` APKBUILD, MR 6041 / oxygen pattern | `msm-firmware-loader.sh` on `main` |
| Needs | A public repo hosting the base file from a stock river firmware image (never this phone's dump); accepting unclear redistribution | Maintainers accepting a vendor-partition read; reaches users only with 1.10.0+ |
| For it | Policy ranks packaging higher; precedent for three Motorolas | Region variants exist; vendor mount already used |
| Against | Licence unclear; unknown whether all XT1962 variants share the base file | !6 and !12 were closed |

Test checklist (either route):

- [ ] Keep a copy of the hand-installed NV file off the phone, then delete it.
- [ ] Install the built package (A) or the patched loader (B); reboot.
- [ ] `wlan0` appears; no `Failed to load nv file` in dmesg; joins Wi-Fi.
- [ ] B only: `readlink /run/msm-firmware-loader/target/WCNSS_qcom_wlan_nv.bin` points into
      `mnt/vendor_a`.
- [ ] `pmbootstrap ci` (A) or `shellcheck msm-firmware-loader.sh` (B).

## Touch

Nothing to change: the kernel package builds the msm8953-mainline tag with no patches
and has `CONFIG_TOUCHSCREEN_HIMAX_HX83112B=m`. See [msm8953-mainline.md](msm8953-mainline.md).

## Open questions

- NV route A or B (maintainers decide).
- Do XT1962-1/-4/-5/-6 ship the same base NV file? Not verified.
- Does Nura reflash lk2nd when `lk2nd-msm8953` is upgraded? Not verified.
- Does ValPackett already carry fixes for river's Wi-Fi or modem? Ask before opening MRs.
