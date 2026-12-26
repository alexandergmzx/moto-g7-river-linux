# riverX18 as the daily kernel, with riverX15 as the way back

[riverX18](riverX18.md) becomes lk2nd's default boot entry, [riverX15](riverX15-daily.md) the second and Nura's kernel the third. These are writes to `/boot` and
`/usr/lib/modules` only. The kit is riverX15's, which installed that kernel on 2026-12-24, with other names and sums.

**Why:** calls need riverX18. Started from memory it is gone after any restart, and riverX15 then has no sound in calls. Installed, it comes back by itself.

**What does not work on it yet:** automatic charging. Its units run on riverX15 only, so charging must be switched off before the install and stays off.
To charge: `install.sh undo`, or Motorola's fastboot. **After a restart, calls also need the quiet call profile again**: the installed sound profile has no call routes.

## What changes on the phone

| File | Goes to | SHA-256 |
| --- | --- | --- |
| `vmlinuz` | `/boot/riverX18/` | `ef8d1514f054f8cdfbcae2d760f24c3afd662988a20866ae306172ac2fee8587` |
| `initramfs` | `/boot/riverX18/` | `e3e4e028eac4c79c3cb76f0e4091326e72ad9769d7d6b225ad24ff7ab663505c` |
| `sdm632-motorola-river.dtb` | `/boot/riverX18/` | `0d662f0c7ae988ae91fb2ac6f6be31702df321597a97c6db6397a32613a6388f` |
| module archive, 874 files | `/usr/lib/modules/7.1.3-riverX18/` | `282f02f4f10a00c22728b7f7f95fc12b527ce9e5e19f004c27d775eadadc02e7` |
| `extlinux.conf` | `/boot/extlinux/` | `0003dc39734246eff5341f9d900e879220412e190352c46c1ea45f5c9ca5d35e` |
| today's menu, kept | `/boot/extlinux/extlinux.conf.riverX15` | `08b12a88d436dda90fa7aeb73cc032967818806e505d3404913a53369d98eb2f` |

- riverX15's files are not written. riverX12's files stay on the phone; only its menu entry goes.
- The boot options are riverX15's. The speaker firmware stays off (`amp_fw` is not set), and the volume ceilings are riverX15's.
- Nothing is flashed or erased, the slot does not change, and no partition is written directly.

## Tools

In `build/riverX18-daily/`, not in Git. `install.sh` refuses if a file differs from the list or this record names another list.

| File | SHA-256 |
| --- | --- |
| `SHA256SUMS` | `5cdd68e35f09066b8c24015d2967cb427423bf3c2cbb65834d90de77c13ce80d` |

`install.sh check`, `run`, `after`, `undo` and `remove` are those of [riverX15's record](riverX15-daily.md#tools), and so are the steps: modules first, then a start of the normal
image from memory with all checks, then the kernel files, the boot menu as the last write, and a restart with the same checks. Any failure before the menu leaves riverX15 as it was.

`run` also asks for a pass of the newest trial (`build/riverX18/run.sh run`), a root filesystem backup of at most 3 days on two disks, and charging switched off.

Host tests: `tests/river-x18-daily/run.sh`.

## Way back

`install.sh undo`, from any state in which the phone answers or shows a fastboot screen. By hand on the phone:
`sudo cp /boot/extlinux/extlinux.conf.riverX15 /boot/extlinux/extlinux.conf && sync`, then restart. If nothing answers: hold only Power 10-15 s; from off, Power + Volume Down
until a fastboot screen shows; then `install.sh undo`. Never both volume keys.

Approval: approved by Alexander on 2026-12-26: install riverX18 on the phone instead of starting it from memory.

## Outcome

2026-12-26: **installed, every check passed** from RAM and from the disk: release, modules, microphone supply, three cameras, Bluetooth, video decoder, flash, proximity, volume ceilings, charge enable off.

- **The first try stopped before the boot menu:** no camera was listed. The main back camera had not answered at that start (timeout on its control bus), and one missing camera hides all three. The same happened once
  in 24 starts of riverX12, and riverX18 changes nothing in the camera's code. The second try saw all three cameras on both starts.
- riverX15 had started normally again before the menu was changed.
- After the install the outdoor kit ran its indoor rehearsal on riverX18: the call profile is set by the kit itself, once per start, and "sound in calls possible" reads yes. No SIM, no call.
- The low-battery guard runs on riverX18. **Open: automatic charging.**
