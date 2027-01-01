# River: dark and charging when switched off with a cable in

Goal: River is switched off with the cable in. It then stays dark and charges. Status: research, the decision program, and since 2027-01-01 a service that only writes down what it would do (step 4). River still starts normally with a cable in.
Marks: **[S]** shown by a source, **[I]** inferred, **[U]** unknown. `build/`, `backups/` and `artifacts/` are git-ignored, so they have no links.

**In short**

- River cannot stay truly off with a cable in. The cable starts it again. The way out is to notice such a start and keep it dark.
- The power chip tells us the reason: measured on 2026-12-31, 5 of 5 (step 1). Everything else depends on it.
- No partition is written. lk2nd stays as it is.
- **Changed on 2026-12-31:** the [installed charging](../../devices/river/approvals/riverX18-wall.md) also takes wall chargers, at up to 2 A, and begins by itself at every start of River. So a dark River would charge overnight at a wall charger. At a PC that is off or asleep it still would not.
- **Still to try before it:** a start of River while it is at the wall charger. So far the cable always went in with River running.

## What happens today

- After a power-off with the cable in, River starts by itself. Seen in 10 of 10 recorded power-offs. The system is back after 15 to 30 s. **[S]** ([worklist](../../devices/river/worklist.md), `build/handson/contact/runs/cold-boots.log`, [log of 2026-12-10](../../devices/river/logs/2026-12-10-hx83112a-luca-v1.txt))
- Without a cable it stays off. **[S]** ([short trial](river-lowbatt-short-trial.md), line 3)
- Motorola's own log holds 11 separate cable starts. In each the first loader reads `PON1=0x20`. Then aboot says `Entering charging mode` and passes `androidboot.mode=charger`. **[S]** (`logs.img` in `backups/river/2026-12-12-fetch-2`, `2026-12-19-fetch`, `2026-12-21-fetch`)
- **A lightning bolt is on the screen while the cable starts River**, seen by Alexander on 2026-12-31 during power-offs with the cable in. It comes before Linux, so it is most likely the charging picture of Motorola's aboot, which would fit the "charging mode" in its log. Whether the battery gets current in those seconds is not measured. **[I]**
- Other starts read differently: restart `0x21`, Power key from off `0xa0`, Power held until reset `0xa1`, one start `0x25`. **[S]** (same logs)
- One of the 11 was on a source that was not a PC (`Charger SRC: FLOAT`). **[S]**
- The first loader reads the value before aboot runs. So aboot does not cause the start. How the second power chip (PMI632) triggers it is not known. **[I]**
- aboot still loads lk2nd. lk2nd ignores the charger mode and passes nothing on to an extlinux kernel. So Linux sees no flag. **[S]** ([lk2nd](https://github.com/msm8916-mainline/lk2nd) 23.1: `lk2nd/device/2nd/parse-cmdline.c:90-104`, `app/aboot/aboot.c` `update_cmdline2()`, `lk2nd/project/base.mk:63`)
- Linux can read the same byte: PM8953 register `0x0808`, through debugfs. After a restart and after a forced restart it read `21`, again on riverX18 on 2026-12-31. **[S]** (`build/river-charger/charge-reset/*/pon-after.txt`, taken on river29)
- Correction: [riverX12-daily](../../devices/river/approvals/riverX12-daily.md) says a Power press started the five cold boots. The kernel was already running before the script asked for the press. The cable did it. **[S]** for the times, **[I]** for the match with Motorola's log.

## How others do it

- **Android** does not stay off either. A small program shows the battery. It powers off 10 s after the cable goes, and restarts when Power is held for 2 s, if the battery is not too low. **[S]** ([healthd_mode_charger.cpp](https://android.googlesource.com/platform/system/core/+/refs/heads/main/healthd/healthd_mode_charger.cpp))
- **postmarketOS, old way:** a charging picture in the initramfs. Switched off, because it worked badly on many devices and was not maintained. **[S]** ([issue 1064](https://gitlab.com/postmarketOS/pmaports/-/issues/1064), [merge request 2111](https://gitlab.com/postmarketOS/pmaports/-/merge_requests/2111))
- **postmarketOS, Xiaomi "sheng":** one early systemd service holds the start, shows a picture, and powers off after unplugging. A long press restarts. This is the best model for River. Only the trigger must differ, because River gets no `androidboot.mode`. **[S]** ([xiaomi-charger-mode](https://github.com/ianchb/xiaomi-charger-mode))
- **Known trap:** with a nearly empty battery the start uses more than the charger gives. The phone goes off, the charger starts it again, and so on. **[S]** ([issue 2594](https://gitlab.com/postmarketOS/pmaports/-/issues/2594))

## The way for River

One early service reads the reason and decides. It runs after `sys-kernel-debug.mount` and `local-fs.target`, and before the login manager. A systemd generator is not suitable: debugfs is not mounted yet at that point.

The first version keeps the normal system and only leaves the screen and the login manager off. Charging, guard, SSH and the low-battery guard then run as they do today. A smaller system can follow later. This order is a judgement: less new code, less risk.

**Before any step on the phone:** Alexander says River is free. Agree with whoever does the charging work. A verified backup exists. The battery at rest is well above 3.9 V.

1. **Measure the reason. No hands, but somebody must be near.** **Passed on 2026-12-31:** after 5 of 5 power-offs with the cable in at a PC `0808` read `20`, `0809` to `080f` all `00`, `1310` read `10` and `1362` `0c`; the restart afterwards read `21`. River was back within about 35 s each time. Cable in at an awake PC. Stop charging, and check for `driver unloaded, charging off` in the journal. Read the registers listed in the next section. Then `systemctl poweroff` over SSH. Wait for the new start and read them again, the charger registers before the driver step runs. Do 5 rounds, then one ordinary restart.
   - *Pass:* `0808` is `20` in all 5 rounds, `080a` and `080b` are `00`, and the restart gives `21`. *Stop* if `0808` has bit 0 set after a power-off: that was a reset, not a cable start.
   - *Way back:* nothing is changed. If River stays off, press Power.
2. **Key starts. Two short presses, three times, in a sitting that is held anyway.** River off, start with Power: three times with the cable in, once without. With the cable in, press before it starts by itself.
   - *Pass:* bit 7 is set each time. If a key start with the cable in also reads `20`, a wanted start would stay dark. Then this plan must change. *Way back:* none needed.
3. **Write the decision on the PC.** Done 2026-12-31: [river-off-charge](../../devices/river/fixes/off-charge/river-off-charge), with [its test](../../tests/river-off-charge/test_decide.py). It only decides. It rests on step 1, which is measured. Dark only if all are true: `0808` is exactly `20`; `080a` and `080b` are `00`; the plug-in bit (PMI632 `1310`, bit 4) is set; the kernel is riverX18; the word for this mode is in the append line of the daily boot entry; the switch file is there; the start count is below 3. Everything else, also a read error, is a normal start. Do not use the power-off reason `080c`: Motorola's log shows none after cable starts.
   - *Test:* all values `00` to `ff`, unreadable, damaged count, wrong kernel, missing word. Take out one rule at a time: a test must fail. *Way back:* delete the files.
4. **Log only. No hands.** The service writes what it read and what it would do. It changes nothing else. **Installed on 2027-01-01** ([how, and undo](../../devices/river/fixes/README.md#why-river-was-started-written-down-2027-01-01)); the first restart is logged correctly: `0808` read `21`, answer "normal". A start by the cable or by the Power key is not in the log yet.
   - *Test:* some days of normal use, one power-off with the cable in, several restarts. Every line must be right. *Way back:* disable the service.
5. **Dark start as a rehearsal. No hands.** A one-time file on disk (not in `/run`, which is empty after a power-off) forces the mode for the next start. The service deletes it and syncs before it does anything else. A timer restarts River after 20 minutes. Do not rehearse with `systemctl isolate`: it stops the modem and the USB network of the running system.
   - The mode sets `HandlePowerKey=ignore` for logind before the controller starts. Otherwise a short press powers off, and the cable starts River again. **[I]**
   - *Pass:* backlight off, SSH works, controller and guard active, a charge starts and stops. Then kill controller and guard once each during a charge: charging must go off. *Way back:* the timer, or a restart over SSH.
6. **Real cable start. No hands.** Create the switch file, add the word, power off with the cable in.
   - *Pass:* 3 of 3 starts stay dark, a restart gives the normal system, and the third counted start gives the normal system. *Way back:* delete the switch file and restart.
7. **Cable out and Power key.** Cable gone for about 2 minutes: orderly power-off. Android waits 10 s, but a PC that sleeps or restarts can drop its port for longer. Power held about 1 s: buzz at once, then restart. A short press shows or buzzes the state: charging, full, waiting, fault.
   - *Test:* use a port that loses its voltage when the PC is switched off, so no hands. River must stay off for 5 minutes and start dark when the voltage returns. The key needs one short sitting. *Way back:* as in step 6.
8. **One long charge at a PC that stays on.** *Pass:* one start only, no fault, about 92 % by the voltage at the end. *Way back:* as in step 6.
9. **Later, each a separate decision:** a smaller system, no buzz and picture at the start, a wall charger, which the installed charging takes since 2026-12-31.

SSH and the USB network stay in the mode for good. They are the only way in without hands.

If Linux cannot use `0808`, one fallback is left: the text `androidboot` in the append line makes lk2nd pass Motorola's whole line on. **[I]**, never tried. It also brings a foreign `root=` and `init=` and the serial number into every log. A check inside lk2nd is the last resort. Nothing known so far needs it.

## What is not known yet and how to measure it

| Question | How to measure | Hands |
| --- | --- | --- |
| Does Linux read `20` after a cable start? | Step 1: map `0-00`, `0808` to `080f` | no |
| Is charging off after a real power-off? If not, the driver step files a fault and blocks charging | Step 1: map `0-02`, `1006 1042 1061 1070 1370 1651 1653`. `1042` bit 0 must be 0 | no |
| Does the PMI632 name the cable itself? | Step 1: map `0-02`, `0804 0805 0808-080f 08c0-08ca 1310` | no |
| Does a key start with the cable in look different? | Step 2 | yes |
| Does a crash after a cable start clear the `20`? | First an ordinary restart (step 1). A crash test only later, with approval | no |
| Does the port alone carry River with charging off? | Step 5: battery current at 0 or above for one hour, `1042` at `00` | no |
| Can the backlight stay off without a desktop? | Step 5: backlight state, then one look | one look |
| How long do Motorola's logo and lk2nd light up? They cannot be avoided without changing the boot chain | A camera or one look in step 6 | one look |
| What does aboot do with a nearly empty battery? | Do not provoke it. Read the log if it happens | no |

## Risks

- **No charge at a sleeping PC, or at a charger that River does not accept.** Today the lit screen at least shows that River is on. In the dark nobody notices. So the state sign in step 7 is needed before daily use.
- **Nearly empty battery.** Below 3.40 V at rest the controller does not charge. River would sit dark and drain, and the low-battery guard does not switch off while a cable is in. Decide a floor before step 6: give a sign, write the reason to disk, and restart once into Motorola's fastboot, which does charge ([guide](../guides/river-fastboot-topup.md)). The way back from there needs a PC.
- **Start loops.** Keep the count on disk and raise it at every cable start. Clear it only after 10 minutes of steady running, not at a power-off. A collapse before the service runs is not counted. This loop is possible today as well. **[I]**
- **Other systems.** `0808` describes the last start of the chip, not the running system. A kernel started from RAM or another menu entry can still read `20`. The word in the append line guards against that. A package installation may reset the boot menu; then the word is gone and River starts normally, which is safe.
- **Shutdown hang.** A power-off can hang and end in a start by itself ([study](river-shutdown-hang.md)). After a cable-out that means a full start on battery. Log it. Power off again once at most.
- **Hard ends.** Three unclean ends in a row block the charger driver, five block the new gauge driver. Compare their files in `/var/lib` before and after each test. Never use `poweroff -f`.
- **Lab scripts.** Some switch River off with the cable in and expect the full system, for example `build/handson/contact/cold-boots.sh`. Search for them before step 6.
- **Alarms.** A phone that looks off must not ring. Decide what an alarm does in this mode.
- **Local only.** Nura, msm8953-mainline and phoc would not take this work. Nothing from here goes there.
