# River: next session with Alexander

Short list for the next hands-on session; the full list is [worklist.md](worklist.md).
Replace this file's contents each time. Written 2026-12-10.

## 1. Finish the touch tests for Luca Weiss's series (about 15 minutes)

Installed now: his module (`2de9ee34…`) and the dtb without `l10` always-on (`8f7e06e1…`).
Passed so far: probe, 45 s position test, screen off/on cycles
([log](logs/2026-12-10-hx83112a-luca-v1.txt)). From the desktop, in the repo:

    OPTS="-o UserKnownHostsFile=devices/river/.known_hosts -o IdentitiesOnly=yes -i $HOME/.ssh/id_ed25519"

| Test | Command (desktop) | Phone side |
| --- | --- | --- |
| Suspend/resume | `ssh -t $OPTS user@172.16.42.1 'sudo systemd-run --on-active=5 systemctl suspend'` | Wait 15 s after the screen goes off, press Power, swipe. Then read `/sys/power/suspend_stats/success` (should be 1) and the kernel log |
| Module reload, screen on | `ssh -t $OPTS user@172.16.42.1 'sudo modprobe -r himax_hx83112b && sudo modprobe himax_hx83112b'` | Screen on during the command; swipe afterwards |
| Probe with the screen off | Same command | Screen off first, run it, then screen on and swipe |
| 5 cold boots | `ssh -t $OPTS user@172.16.42.1 'sudo poweroff'`, then hold Power to start | After each boot, unlock with touch. Wait for SSH before the next one |

The touches (`evtest`) and the interrupt count for each test are captured and added
to the log.

## 2. Choose which touch version stays

If everything passes, keep Luca's version (it is what upstream will carry). Then, on the
desktop only (no phone writes):

- copies the current files to `artifacts/river/himax_hx83112b-local-7.1.3-msm8953.ko` and
  `artifacts/river/sdm632-motorola-river.himax-hx83112a-l10on.dtb`, then copies Luca's module
  and the no-`l10` dtb over the names `river-apply-fixes.sh` expects
  (`himax_hx83112b-7.1.3-msm8953.ko`, `sdm632-motorola-river.himax-hx83112a.dtb`);
- rewrites `artifacts/SHA256SUMS` to match, keeps `river-himax-hx83112a.dts` as the
  no-`l10` source and records the old one;
- runs `scripts/river-apply-fixes.sh --check` (should report all four fixes present);
- updates `fixes/README.md` (fix 4), `device.md` and the worklist; commits.

If something fails, revert with the commands from the 2026-12-10 session (old module and
dtb back, reboot) and the log records what failed.

## 3. Your Tested-by reply

Yours to write and send (kernel list, the series' thread on lore, `b4` can reply). Evidence:
the log above. Disclosure per [kernel.md](../../docs/upstream/kernel.md).

## 4. Installs on the desktop (sudo)

    sudo apt install git clang lld llvm make bc flex bison libssl-dev libelf-dev \
        dwarves python3-venv b4 shellcheck git-filter-repo
    pipx install pmbootstrap

With `b4` in place the desktop fetches the QGauge, SMB5 and PMI632 flash series (patchwork's bot
check blocks plain downloads) and can start the cross build in
[custom-kernel.md](../../docs/guides/custom-kernel.md).
