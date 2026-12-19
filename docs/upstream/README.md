# Upstream contributions

What river's local fixes would need to reach the projects they belong to: research,
evidence and test checklists for Alexander. Nothing here is text to send. Every patch,
commit message, MR, issue, test report and wiki edit is written by Alexander, in the form
each project accepts.

Facts were checked on 2026-12-10 (UTC) unless a note gives another date. Re-check a
project's rules before contributing; they change.

| Note | Covers |
| --- | --- |
| [kernel.md](kernel.md) | Mainline Linux: Tested-by on Luca Weiss's HX83112A series; the Madera suspend fix; river board dts (later) |
| [msm8953-mainline.md](msm8953-mainline.md) | The kernel fork Nura builds: river touch dts |
| [lk2nd.md](lk2nd.md) | Bootloader: BOE panel to touchscreen mapping |
| [pmaports.md](pmaports.md) | Nura packages: MR mechanics, Wi-Fi NV file route |
| [rmtfs-tqftpserv.md](rmtfs-tqftpserv.md) | Modem: rmtfs A/B slot, tqftpserv per-phone files |
| [wiki-and-testing.md](wiki-and-testing.md) | v26.12 test report, wiki status |

Local fixes on the phone, with undo steps: [devices/river/fixes/README.md](../../devices/river/fixes/README.md).

## AI policy per project

| Project | Rule | Source | What it means here |
| --- | --- | --- | --- |
| Nura (pmaports, msm-firmware-loader, issues, chat) | Forbids "Submitting contributions fully or in part created by generative AI tools", and also "Recommending generative AI tools to other community members". Violations escalate under the Code of Conduct, up to bans. | [Nura AI policy](https://docs.nura.eco/policies-and-processes/development/ai-policy.html); the pmaports MR template links it | Alexander writes the code, commit messages, MR and issue text himself. Do not mention or recommend AI tools in Nura spaces. |
| Nura wiki | "The writing must must also be from yourself. This means avoiding: AI/LLMs assisted writing." | [Wiki rules and style guide](https://wiki.nura.eco/wiki/Help:Wiki_editor%27s_guide/Wiki_rules_and_style_guide) | Same: Alexander writes every edit. |
| msm8953-mainline/linux | barni2000: "Yes, i dont merge any AI assited work" (2026-09-04). He did merge FROMLIST/FROMGIT picks of list patches that carry `Assisted-by: LLM`. | [PR #258](https://github.com/msm8953-mainline/linux/pull/258) | Alexander writes his own commits. Ask before carrying Luca's patch, which carries `Assisted-by: Gemini`. barni2000 also maintains both Nura msm8953 packages. |
| Mainline Linux | Disclose tool-generated content in the changelog or cover letter; maintainers may reject it without review. "AI agents MUST NOT add Signed-off-by tags." | [generated-content](https://docs.kernel.org/process/generated-content.html), [coding-assistants](https://docs.kernel.org/process/coding-assistants.html) | Allowed with disclosure; Alexander signs off himself. |
| lk2nd | No written rule. A PR disclosing AI assistance (`Assisted-by` trailer) was merged by TravMurav on 2026-12-09. | [lk2nd PR #787](https://github.com/msm8916-mainline/lk2nd/pull/787) | Allowed in practice if disclosed. |
| rmtfs, tqftpserv (linux-msm) | No written rule found (no README/CONTRIBUTING in rmtfs). | | Treat like the kernel: disclose, sign off yourself. |

## Tracker

Status values: `idea`, `testing`, `asked`, `sent <link>`, `merged <ref>`, `dropped`.

| Item | Project | Route | Status | Next action | Deadline |
| --- | --- | --- | --- | --- | --- |
| v26.12 river test report | Nura pmaports | Comment on [issue 5102](https://gitlab.nura.eco/nura/pmaports/-/work_items/5102) using the wiki template; written by Alexander | idea | Fill the checklist in [wiki-and-testing.md](wiki-and-testing.md); needs a gitlab.nura.eco account (admin approval, about a day). The testing period is over and no report is recorded here: Alexander decides whether it still helps | 2026-12-13, passed |
| Tested-by on Luca Weiss's HX83112A series | Mainline Linux (linux-input) | Plain-text reply-all to patch 2/3 | testing | The checklist was run on river on 2026-12-10 and passed, except that a load with the screen off fails silently and the two touch slots were not captured (results in [kernel.md](kernel.md)). Left: look at the thread again, set up a plain-text mail client; Alexander writes the reply | none (driver patch unanswered since 2026-08-21) |
| River touch dts (Himax node, Novatek disabled) | msm8953-mainline/linux | GitHub PR: FROMLIST picks of Luca's 1/3 and 2/3, then Alexander's dts commits | idea | Ask barni2000 which base branch, and whether he takes the FROMLIST pick with `Assisted-by: Gemini` | none |
| BOE panel touchscreen mapping | lk2nd | GitHub PR on `main` | idea | Can open after the msm8953-mainline PR; ask to merge after it lands | none |
| rmtfs A/B slot | Nura pmaports (soc-qcom-msm8953) | Issue first, then MR: `qbootctl` wrapper + `rmtfs.service.d` drop-in in a new modem-systemd subpackage | idea | Test reboots/power-offs for crashdump (rmtfs #38); open the issue tagging barni2000, vipaoL, ValPackett | none (request `backport-to-v26.12`) |
| tqftpserv populate-readwrite | Nura pmaports (soc-qcom-msm8953) | Same MR as rmtfs, separate commit: `Wants=` drop-in on `tqftpserv.service` | idea | Switch local fix 3 to the shipped unit and test | none |
| WCNSS NV file | Nura pmaports or msm-firmware-loader | Ask maintainers first: package the file, or vendor fallback in the loader | idea | Ask in the rmtfs issue | none |
| Madera interrupt fix for suspend | Mainline Linux (irqchip) | Bug report or single patch, Alexander's choice | testing | Open checks in [kernel.md](kernel.md#1c-madera-suspend-fix-status), first a codec interrupt after a resume | none |
| Wiki river status | Nura wiki | Talk to ValPackett (page maintainer) first | idea | After fixes land; agree on a panel/touch variant table | none |
| River board dts in mainline | Mainline Linux (linux-arm-msm, devicetree) | Only with Val Packett, its author | idea | Ask Val whether she plans it | later |

Mobile data needs nothing upstream: the earlier stall was a line without a data plan
(see device.md, timeline of 2026-12-09).

## Publishing this repository

What may and may not be public, and the checks that enforce it, are in
[../privacy-policy.md](../privacy-policy.md). This repository and its GitHub copy share one sanitized history
(since 2026-12-18); the older, unsanitized history stays private. Before each approved push, run the strict guard
and audit a fresh clone (`scripts/publish-audit.sh`).
