# Bad-boot drill: a boot entry that cannot start, and the way back

Prepared on 2026-12-19, not run. Before riverX12 becomes the daily kernel
([record](riverX12-daily.md)), this shows once that a bad default entry leaves the phone where the
PC can repair it.

## Question

Does lk2nd stop in its own fastboot by itself when the default boot entry is unusable, and does
the written way back work from there without keys?

## What should happen, from lk2nd's source

lk2nd 23.1 (`lk2nd/boot/extlinux.c`, `lk2nd/boot/boot.c`) boots the default entry only:

- Before it loads anything, it checks that the kernel, device tree and initramfs exist. One
  missing file, and it gives up on that menu. **It never tries the second entry.**
- It then looks for a menu on the other partitions, and after that for an Android image behind
  itself in `boot_a`, which is empty. Then it opens its fastboot.
- Seen once already: on 2026-12-11, before the root filesystem was flashed, it opened its fastboot
  by itself.

So river29 as second entry does not help by itself: the way back is always fastboot or SSH.

## What changes on the phone

Only files in `/boot/extlinux/`, on river29's running system:

| File | Change |
| --- | --- |
| `extlinux.conf.before-drill` | New: copy of today's menu (`d9960f2d…`). Deleted at the end |
| `extlinux.conf` | The drill's menu (`ccdea583…`): today's, plus the entry `drill` as default. Put back at the end |

The entry `drill` names river29's kernel and initramfs, which lk2nd may only look for, and the
device tree `/drill/no-such-device-tree.dtb`. The script refuses if `/boot/drill` exists.
`/boot/river29/` is never written. Its three sums are read before, after the menu change, before
the last restart and at the end. Nothing is flashed or erased, and the slot does not change.

## Tools

Local, in `build/roadmap/install-x12/` (not in Git):

| File | What |
| --- | --- |
| `drill.sh check`, `run`, `recover` | Desk check; the drill; the way back after any stop |
| `DRILL-SHEET.md` | One page for the person at the phone, with the commands by hand |
| `phone.sh` | The phone side. Each file is written beside its old self, flushed, read back from the disk, then renamed |
| `files/`, `files.sum` | The menus and their sums, made by `prepare.sh` |

`run` refuses, without contacting the phone, unless all of these exist:

- an approval line below that starts with "Approval: approved";
- a complete PASS in the newest riverX12 acceptance run ([record](riverX12.md));
- a root filesystem backup at most 3 days old that passes its check;
- a copy of that backup and of the newest partition backup on a second disk, read back in full.

## Procedure

About 10 minutes, phone on USB at 3.80 V estimated or more, no keys expected. A person stays near.

1. River29 runs, its menu and files have the recorded sums, and no other mounted filesystem
   carries a boot menu.
2. Save the menu, install the drill's, read it back.
3. Plain restart. If it stops in Motorola's fastboot because of a stored restart reason
   ([device.md](../device.md)), one `fastboot reboot`.
4. lk2nd's fastboot must appear by itself.
5. `fastboot boot` of river29's RAM image (`9f080f04…`), SSH, put the saved menu back, check it.
6. Plain restart. River29 must start from the disk. Delete the saved copy.

## Pass and stop

Pass: step 4 without keys, river29 back from the disk, `extlinux.conf` again `d9960f2d…`,
river29's files unchanged.

If river29 or another system starts in step 3, the script restores the menu over SSH and reports a
failure: then the reading of lk2nd is wrong and **riverX12 is not installed** until it is
understood. `install.sh run` refuses after a failed drill until a later one passes.

## Way back

`drill.sh recover`, from any state in which the phone answers over SSH or fastboot. If nothing
answers: hold Power 10-15 s; if needed, from off, hold Power + Volume Down (Motorola's fastboot),
then `recover` again. Never both volume keys, `set_active` or `fastboot flash`.

If the power fails while the menu is renamed, `/boot` (ext2, no journal) could lose the menu file.
lk2nd then finds no menu and should open the same fastboot; `recover` writes the menu anew from
the PC.

## Tested on the PC, 2026-12-19

With a fake phone, without network, under `dash` and BusyBox for the phone side:

- **Interruption at every write:** the drill's menu, the way back and the clean-up, each stopped
  before, in the middle of and just after every writing command. "Just after" also loses
  everything not yet flushed. A model of lk2nd's menu reading then decided what would start, and
  file contents were compared. The answer was always river29 or the drill's own dead end, which is
  lk2nd's fastboot. Repeating the command always finished it, and the undo always gave back
  today's menu. With the flush taken out of the script, the test fails, as it should.
- **Full disk:** 160 cases per shell on a small memory filesystem, 43 of which ran out of space.
  The step ended with a message, the menu and river29 were unchanged, no part of a file was left.
- **The desk side** with the real files: the whole drill, lost answers, a river29 that does not
  start from RAM, TERM at three moments, and 15 ways of missing or wrong gates.

Phone side 1992 checks, desk side 215 checks, none failed.

Not tested: anything on the phone. lk2nd's behaviour is read from its source and modelled. A menu
on an **unmounted** microSD partition would not be noticed: it would show as "another system
started".

## Approval

Approval: approved 2026-12-20 by Alexander, in the session, at the desk

## Outcome

**Passed, 2026-12-20.** With the drill's entry as the default, lk2nd stopped in its own fastboot by itself, 37 s
after the restart; no key was pressed. River29 started from RAM, the saved menu went back, and river29 started from the
disk with no failed service. The menu (`d9960f2d…`) and river29's files are unchanged. The first attempt refused before
contacting the phone because finished sitting windows were still open on the PC.
