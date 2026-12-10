# rmtfs and tqftpserv (modem)

River's modem needs two local fixes ([fixes 2 and 3](../../devices/river/fixes/README.md)).
Both belong in Nura's `soc-qcom-msm8953` package, one MR with separate commits; upstream
rmtfs and tqftpserv need no code change for river. Checked 2026-12-10 (UTC).

**AI policy:** the pmaports part falls under Nura's ban (see [pmaports.md](pmaports.md)):
Alexander writes the issue, the files and the MR himself. linux-msm (rmtfs, tqftpserv) has
no written rule: disclose and sign off yourself.

## Who and how

| Project | People | Route | Source |
| --- | --- | --- | --- |
| [linux-msm/rmtfs](https://github.com/linux-msm/rmtfs) | Reviewers seen: Dmitry Baryshkov (lumag), Konrad Dybcio | GitHub PR, `<area>: <Summary>` titles with `Signed-off-by`; no README, CONTRIBUTING or CI (issue #40 asks for a README) | PR #27 |
| [linux-msm/tqftpserv](https://github.com/linux-msm/tqftpserv) | | GitHub PR, signed-off commits | PR #53 |
| Alpine `community/rmtfs`, `community/tqftpserv` | Aelin (rmtfs packager) | Alpine aports; Nura v26.12 is built on Alpine 3.25 and dropped its own rmtfs package (pmaports MR !7668) | Alpine APKBUILD |
| Nura `soc-qcom-msm8953` | barni2000, vipaoL | pmaports issue, then MR (mechanics in [pmaports.md](pmaports.md)) | |

## rmtfs: A/B slot

| Fact | Source |
| --- | --- |
| Motorola A/B phones have `fsg_a`/`fsg_b`, no `fsg`. Without the right one the modem loops on `Invalid shared ram address from Apps`. Val Packett traced the same crash on river in msm8953-mainline PR #239 (her workaround linked `fsg_b` as `fsg`). | [rmtfs #22](https://github.com/linux-msm/rmtfs/issues/22); [PR #239](https://github.com/msm8953-mainline/linux/pull/239) review |
| rmtfs 1.3 (likely since 1.2; inferred from dates) has `-S <a|b>` ([PR #27](https://github.com/linux-msm/rmtfs/pull/27), merged 2025-12-23). It opens the plain name first and tries `<name>_<slot>` only if that fails, so `-S` is harmless on non-A/B phones. | rmtfs v1.3 `storage.c` |
| Nothing passes `-S`: upstream `rmtfs.service.in` runs `rmtfs -r -P -s`; Alpine's OpenRC confd has no slot option. No upstream issue/PR up to #42 proposes auto-detection. | rmtfs v1.3; Alpine 3.25 |
| River's kernel command line has no `androidboot.slot_suffix` (lk2nd boots the rootfs kernel without it), so detecting the slot from `/proc/cmdline` fails on river. | `devices/river/logs/2026-12-09-nura-dmesg.txt` line 71 |
| `device-qcom-msm8953` already depends on `qbootctl` and `msm-firmware-loader`; the loader already parses `qbootctl -a` (`Active slot: _[ab]`). | device-qcom-msm8953 APKBUILD |
| [rmtfs #38](https://github.com/linux-msm/rmtfs/issues/38) (open): `-S` from `qbootctl` in a wrapper sent OnePlus 6/6T (sdm845) into Qualcomm crashdump at power-off/reboot. Untested on msm8953. | issue |
| On this phone the `fsg_a` and `fsg_b` backups differ. The local fix serves `fsg_a`; Val's workaround used `fsg_b`. Which is correct was never checked. | `backups/river/2026-12-10-fetch/SHA256SUMS` |
| Minor upstream quirk: `if (!slot_suffix)` in `storage.c` never triggers (static array). | rmtfs v1.3 |

Route the research recommends: a systemd drop-in for `rmtfs.service` in a new
`soc-qcom-msm8953` modem-systemd subpackage, starting a small wrapper (under
`/usr/libexec`) that asks `qbootctl` for the active slot and adds `-S` only when one is
found. Not a hard-coded `-S a` (wrong if a phone boots slot b). Open a pmaports issue first,
tagging barni2000, vipaoL and ValPackett, to agree on where slot handling belongs (pmaports,
Alpine's package, or rmtfs reading GPT slot attributes). OpenRC needs a separate change
in Alpine's confd; out of scope unless tested.

Test checklist (on river):

- [ ] Remove `/etc/systemd/system/rmtfs.service.d/slot.conf`, `daemon-reload`; install the
      built package (`pmbootstrap sideload`); reboot.
- [ ] `rmtfs` log shows `fsg_a` opened; modem `running`; `mmcli -m any` sees it; IMEI
      equals the bootloader's (compare against `private.md`, never paste it anywhere).
- [ ] `-r` still in effect: `modemst1`/`modemst2` unchanged (compare a fresh read-only
      `fetch` against the backup only if Alexander wants to; that is a phone access).
- [ ] 10 reboots and 10 power-offs; watch for crashdump mode (rmtfs #38). Leaving crashdump
      on river is not verified; probably like EDL (hold Power 10 to 15 s), not tested.
- [ ] `qbootctl -a` output recorded (read only; never `set_active` on river).
- [ ] `pmbootstrap ci`.

## tqftpserv: Motorola per-phone files

| Fact | Source |
| --- | --- |
| The modem reads IMEI-SV and datablocks from `/readwrite/...` over tqftpserv; on Motorola these live in `persist/rfs/msm/mpss/`. | fix 3 |
| tqftpserv ≥ 1.2 uses `/var/lib/tqftpserv` (1.1.1 used `/tmp/tqftpserv`; the upstream README still says `/tmp`). | [v1.3 translate.c](https://github.com/linux-msm/tqftpserv/blob/v1.3/translate.c) |
| tqftpserv 1.3 ships `populate-readwrite.sh` and `tqftpserv-populate-readwrite.service` ([PR #53](https://github.com/linux-msm/tqftpserv/pull/53), written for motorola-dubai). The script mounts `persist` read-only, `cp -r rfs/msm/mpss/*` into `/var/lib/tqftpserv`, writes `readwrite_ready` and exits early once that exists. Under `set -eu` it fails on phones whose persist has no `rfs/msm/mpss`. Alpine 3.25 ships both as `/usr/bin/populate-readwrite.sh` and `/usr/lib/systemd/system/...`; upstream master moved the script to `/usr/libexec/tqftpserv/`. | v1.3 files; pkgs.alpinelinux.org |
| Nura's base preset does not enable the unit. motorola-dubai enables it with a device preset ([MR 9801](https://gitlab.nura.eco/nura/pmaports/-/merge_requests/9801), merged 2026-10-21). | `90-base.preset` |
| Nura's systemd apk trigger presets only unit files that are newly added. A new preset for the already installed unit would not enable it on upgrade; a `Wants=` drop-in on `tqftpserv.service` would. | `postmarketos-base-systemd` trigger |
| OpenRC side: `moto-modem-rfs-setup` (enabled on every msm8953 OpenRC install) still links `/tmp/tqftpserv`, which tqftpserv ≥ 1.2 ignores, so it looks broken on v26.12 too (inferred from code, not tested). | `moto-modem-rfs-setup.openrc` |
| The MSM8953 wiki page still points to a patched tqftpserv fork and `/tmp`. | [SoC wiki page](https://wiki.nura.eco/wiki/Qualcomm_Snapdragon_450/625/626/632_(MSM8953)) |

Route: in the same MR as rmtfs, a separate commit adding a `tqftpserv.service` drop-in
that wants (and orders after) `tqftpserv-populate-readwrite.service`; reference the unit,
never the script path. A separate commit may fix the OpenRC script's target folder; say
it is untested if it is. Optional upstream: a tqftpserv README fix (`/var/lib/tqftpserv`
and the populate unit), disclosed and signed off.

Test checklist (on river):

- [ ] Copy `/var/lib/tqftpserv` off the phone first. The modem has written into it; note
      that the populate script does `cp -r` over existing files unless `readwrite_ready`
      exists (inferred from the script).
- [ ] Local first (fix 3, "Preferred fix", in `devices/river/fixes/README.md`):
      `systemctl enable tqftpserv-populate-readwrite.service` with an emptied `/var/lib/tqftpserv`; reboot; `readwrite_ready` and `mot_rfs/imei_sv`
      exist; modem online, registered; no `unable to open /readwrite/...` in the tqftpserv log.
- [ ] Then with the packaged drop-in instead of the manual enable: same checks.
- [ ] Second boot: script exits early (marker), modem still online.
- [ ] `pmbootstrap ci`.

## Open questions

- Where should slot handling live: pmaports wrapper, Alpine's rmtfs package, or rmtfs
  itself via GPT attributes?
- Does `-S` cause crashdump at power-off on msm8953 (rmtfs #38)?
- `fsg_a` or `fsg_b`: which copy is the right one on this phone?
- Enable populate-readwrite for every msm8953 phone or only Motorola ones? Phones without
  `rfs/msm/mpss` in persist would get a failing unit at every boot.
