# Approval sheets for test kernels (river)

**Status: in force since 2026-12-11.** Alexander approved the wording below as written ("Approve as
written", 2026-12-11); it is in the local rules file (safety rules, git-ignored).

Why: Alexander wants most work to run unattended ([feature roadmap](../../../docs/feature-roadmap.md),
Step 0). Under "a yes covers that one command only", test kernels can be prepared unattended, but
nothing can be verified on the phone without him.

## The rule (local rules file, safety rules, since 2026-12-11)

> Test kernels on river may be approved as a whole: an approval sheet
> `devices/river/approvals/river<N>.md` is written (boot image SHA-256, what is new, the exact list of
> allowed actions, stop conditions, battery floor). When Alexander approves a sheet in chat,
> his words and the date are recorded in it, and then, without asking again and
> only for that kernel, these steps are allowed: copy its module folder to `/usr/lib/modules/` (a new folder, never
> over an existing one); boot it from RAM by the hands-free route; load the modules the sheet
> names; run the reads and captures the sheet names (output to `/tmp`); reboot to Nura's own
> kernel; put the phone into Motorola's fastboot to charge and bring it back with `fastboot reboot`.
> Never covered by a sheet, always a fresh yes: anything touching charging registers or a
> charger driver; any partition, `/boot`, or installed system file; the speaker above its
> written limits; the first load of anything a review marked "needs a person watching"; any
> further step after an unexpected reset, a failed pass criterion or a battery below the sheet's
> floor (the work stops, the phone goes back on Nura's kernel if possible, and a report follows).

Note (2026-12-12): the rule above is kept as approved. Since 2026-12-12 a plain reboot lands
on the default entry river29 (river26 second, Nura's own kernel third). The `*-daily.md`
files ([river26-daily.md](river26-daily.md), [river29-daily.md](river29-daily.md)) are
`/boot` install plans that needed a fresh yes; they are not sheets under this rule.

## Battery rule (since 2026-12-12)

River's Linux gauge sets the percentage once at boot and Linux never charges the battery (USB
only holds it; Motorola's fastboot charges). So every decision uses the voltage, never the
percentage. Estimated rest voltage: V_est = voltage_now + |current_now| x 0.25 ohm. Levels from
the ATL table at 25 C (`fixes/dt/river-battery-jg30-atl-ocv.dtsi`):

| When | Rule | Left, about |
| --- | --- | --- |
| Any write to the phone (`/boot`, `/etc`, `/usr`, modules) | V_est >= 3.80 V and USB in | 38 % |
| Start of an unplugged run | V_est >= 3.85 V, watchdog running | 50 % |
| Before each hands-on round or load step | V_est >= 3.70 V | 13 % |
| Stop a test | V_est < 3.75 V, or V < 3.55 V twice, or battery > 42 C | 22 % |
| Power off (no USB) | V_est < 3.65 V | 5 % |

Check from the PC: `scripts/river-battery-check.sh write|start|round` (reads only; exit 1 =
refuse). Watchdog for unplugged runs: `scripts/river-batt-guard.sh`, copied to `/tmp` and run
as a root unit (see its header). The old default "3.6 V at rest" left only about 4 %.

## What a sheet contains

1. Kernel release, boot image path and SHA-256, module archive SHA-256, branch and commits.
2. What is new compared with the previous approved kernel, and the review verdict.
3. Allowed actions, as exact commands.
4. Pass criteria and stop conditions, with the battery rule below.
5. What a failure looks like and the way back.
6. The approval: date and Alexander's words, added when he gives them.

Sheets are kept after use, as the record of what ran.
