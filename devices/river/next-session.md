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

The series are already fetched and applied (branch `river-custom`, see the status in
[custom-kernel.md](../../docs/guides/custom-kernel.md)). What blocks the arm64 kernel build is
a compiler. Choose one: install `clang lld llvm` with the line above (matches how Nura builds),
or allow running the kernel.org cross gcc 16.2 already downloaded and checksum-verified in
its scratch folder (was refused by the permission check in the unattended session).



## 6. Optional: two candidate device trees (built 2026-12-10, not installed)

Both are the no-`l10` touch dtb plus small changes; sources in `fixes/dt/`, binaries and sums in
`artifacts/river/`. No buttons needed, but each needs a reboot and your yes for the install.

| Candidate | Change | Risk | What it gives |
| --- | --- | --- | --- |
| `…-i2c2.dtb` (`5d02560c…`) | `i2c@78b6000` (mainline `i2c_2`, pins GPIO 6/7) enabled, no devices on it | Low: a bus controller with nothing bound | Single register reads to identify the haptics chip (DRV2624 at 0x5A in Motorola's common overlay, AW8691 at 0x5B in the research), the SAR sensor (0x28) and the speaker amp (0x40) |
| `…-i2c2-rpmstats.dtb` (`00baf422…`) | the above plus `sram@290000` `qcom,rpm-stats` | Medium: 0x290000 is mainline's address on msm8996/8998/sdm630; downstream msm8953 uses base 0x200000 with the offset at 0x290014, so not confirmed here. A wrong address read could crash | `/sys/kernel/debug/qcom_stats/`: whether the SoC ever reaches deep sleep |

Order: the i2c2 one first. For the stats one, blacklist the driver before rebooting
(`echo 'blacklist qcom_stats' | sudo tee /etc/modprobe.d/river-test.conf`), then load it by
hand over SSH (`sudo modprobe qcom_stats`); if the phone resets, it boots fine again without the
module. Remove the blacklist file afterwards.

Reads after the i2c2 boot (bus number from `ls /sys/bus/i2c/devices`; the touch may move from
i2c-0 to i2c-1, nothing in the repo depends on the number): `sudo i2cget -y <bus> 0x5a 0x00`,
`sudo i2cget -y <bus> 0x5b 0x00` (AW8691 answers 0x91, but its reset is on PMI632 GPIO 8, so
no answer can also mean "held in reset"). No `i2cdetect` scan.
