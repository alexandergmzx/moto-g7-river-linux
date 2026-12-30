# River low-battery guard: trial on the phone

Prepared 2026-12-23. **Nothing here has run on the phone yet**; only the host tests have
(`tests/river-lowbatt/test_lowbatt.py`). The guard is [river-lowbatt.sh](../../scripts/river-lowbatt.sh)
with the units in `devices/river/fixes/lowbatt/`. The trial shows that it reads the right values, wakes the
phone, puts it back to sleep, and powers it off once with a raised threshold.

The trial copy lives in `/run`. Nothing is installed, and any restart or power-off removes it together with the
raised threshold, so it cannot switch the phone off again after the next start.

**A dry copy does not protect the battery.** It neither powers off nor puts the phone back to sleep, while its timer
wakes the phone every 3 minutes. Never leave one running unattended: end it with `undo`.

Prepared versions, SHA-256 (`tests/river-lowbatt/test_lowbatt.py` compares them with the files):

```text
373df21df3db194ec725aa3390972072d617444a1f6cd628508ab14ce779878f  river-lowbatt.sh
eddb1c7e3ce1e606b50e1eb368de5a72c3b3c47dcda6e2e46cca5f47a49cc355  river-lowbatt-trial.sh
```

## What the guard does

Every 30 minutes, also from sleep, it makes one check. It powers off only when all of this holds twice, 5 s apart:

- `voltage_now` + |`current_now`| x 0.35 ohm is below 3.65 V (about 5 % on the ATL table at 25 C); the first time the gauge's means are
  used instead when they can be trusted. A measured voltage below 3.35 V counts as well,
- the charger's plug-in bit (`0x1310` bit 4) was read and is clear,
- the current is not positive (not charging).

A missing, failed or odd reading only gives a log line. So does anything in the first 90 s after a start.

| Plug-in bit | Real situation | Below 3.65 V |
| --- | --- | --- |
| set | The cable brings USB power. On riverX12 that feeds the phone but does not charge it | stays on, logs "USB present" |
| clear | No cable, **or a cable in a port without power**, as very likely on 2026-12-21 when the PC was off | powers off |
| cannot be read | Register file missing or changed, or a failed read | stays on, logs "USB unknown" |

The bit follows the voltage on the cable, not the plug. That it clears with the cable still in the phone and the
port off is expected but has not been seen on river: step 6 below checks one form of it, and the
[check with the PC switched off](#separate-check-pc-switched-off) the other.

### Together with river-usb-awake

| Situation | river-usb-awake | The guard after waking the phone |
| --- | --- | --- |
| USB power, battery 3.70 V or more | holds its sleep blocker | leaves the phone awake |
| USB power, below 3.70 V | releases it, suspends after 15 min with the screen off | puts the phone back to sleep |
| No USB power, or unknown | the same | puts the phone back to sleep; powers off below 3.65 V if the bit is clear |
| USB power, script not running | - | puts the phone back to sleep |

- Before this change the guard left the phone awake whenever USB was present. Below the 3.70 V floor, or without
  river-usb-awake, that kept a phone awake that had been asleep.
- Its sleep blocker does not block a power-off.
- During the 5 s between two readings the guard holds a sleep blocker of its own, because its next alarm is not set
  yet. river-usb-awake and UPower must respect it. The phone has systemd 262, where a blocker should also stop root;
  step 3 checks this.

### Together with UPower

On riverX12 the percentage moves. After the flat battery of 2026-12-21 to 23, the phone was suspended at 1 %
about 30 s after a start, and not powered off. The guard's first check comes 2 minutes after a start and wakes the
phone for it, so it should still power off. The `UPower.conf` in the backup of 2026-12-20 has `PercentageAction=2.0`,
`CriticalPowerAction=Auto` and `AllowRiskyCriticalPowerAction=false`. By that file's own comments a suspend is not
expected, so why the phone suspended is open.

### Known gaps

- USB power present but too weak: the battery can still run down while the bit is set, and the guard never powers
  off. This follows from the rule that USB power prevents a power-off.
- With an OTG adapter the phone itself puts 5 V on the port. Whether the bit is then set is not known.
- If the register file changes with a new kernel, every check says "USB unknown" and the guard protects nothing.
  Look for `USB=in` or `USB=out` in the log after each kernel change.

## Before the trial

- riverX12 is running, no charger module is loaded, and no other test runs.
- Battery at rest 3.80 V or more, and up for at least 90 s.
- Stop if a step does not show the expected line. Then run `R 'sh /tmp/river-lowbatt-trial/river-lowbatt-trial.sh undo'`
  and start river-usb-awake again if the cable stays in.
- If the phone does not come back from sleep: press Power once, then do the same.

On the PC, in the repo root. `H` is the phone's Wi-Fi address, because USB networking goes with the cable:

```sh
H=$(cat build/river-charger/.watchdog-wifi)
O="-o BatchMode=yes -o ConnectTimeout=4 -o UserKnownHostsFile=devices/river/.known_hosts -o HostKeyAlias=172.16.42.1"
R() { python3 build/river-charger/bite-sudo.py "$H" "$1"; }      # one command as root on the phone
T='sh /tmp/river-lowbatt-trial/river-lowbatt-trial.sh'
G='sh /run/river-lowbatt-trial/river-lowbatt'
LOG='journalctl -b -t river-lowbatt -n 20 --no-pager'
```

## Part 1: dry run, cable in, no hands

Steps 1 to 3 need nobody. Do step 4 only when someone can press Power if the alarm fails.

1. Copy and set up. The second command must show riverX12, the third must print nothing, and the fourth must print
   the two sums above.

   ```sh
   tar -cf - -C scripts river-lowbatt.sh -C ../tests/river-lowbatt river-lowbatt-trial.sh \
       -C ../../devices/river/fixes/lowbatt . |
       ssh $O user@$H 'mkdir -p /tmp/river-lowbatt-trial && tar -xf - -C /tmp/river-lowbatt-trial'
   ssh $O user@$H 'uname -r; cut -d. -f1 /proc/uptime'
   ssh $O user@$H 'ls -d /sys/module/qcom_smbx /sys/module/river_pmi632* 2>/dev/null'
   ssh $O user@$H 'cd /tmp/river-lowbatt-trial && sha256sum river-lowbatt.sh river-lowbatt-trial.sh'
   R "$T setup"
   R "$G status"
   ```

   Expected: `ok: V_est=... USB=in threshold=3650000 dry=1`, `not standing down`, `timer: inactive`.
   `USB=unknown` ends the trial: the register file is not where the guard looks.

2. Raised threshold with USB present:

   ```sh
   R "$T conf 1 4300000"
   R "$G check"
   R "$T conf 1 3650000"
   ```

   Expected: `low, USB present: ... USB=in threshold=4300000 dry=1`, and no second reading.

3. Does a sleep blocker stop root? Start the timer first, so an alarm would wake the phone if it does sleep.

   ```sh
   R 'systemctl start river-lowbatt.timer'
   R 'systemd-inhibit --what=sleep --mode=block --who=trial sh -c "systemctl suspend; echo suspend rc=\$?"'
   ```

   Expected: an error about the blocker and an rc other than 0. If the phone sleeps, the 5 s between the readings
   are not protected: note it and fix that before any install.

4. Wake from sleep by the guard's own alarm, still dry. The trial's timer runs every 3 minutes, its first check comes
   2 minutes after the start in step 3; wait for that one to show in the log.

   ```sh
   R 'systemctl stop river-usb-awake'      # an error is fine if it does not run
   R "$T sleep"
   sleep 240
   R "$LOG"
   ```

   Expected: a check line, then `DRY RUN: would suspend again: own wake (alarm interrupts ...)`. The phone stays
   awake after it, because this is a dry run.

**Always end part 1 like this**, also when part 2 follows on the same day. Step 4 stopped river-usb-awake, and the
dry copy would keep waking the phone:

```sh
R "$T undo"
R 'ls /tmp/river-usb-awake.sh'          # missing: copy it again, see the fixes page
R 'systemd-run --unit=river-usb-awake -p Restart=always -p RestartSec=5 sh /tmp/river-usb-awake.sh'
```

The last command says that the unit exists if step 4 was not reached; that is fine. The
[fixes page](../../devices/river/fixes/README.md#temporary-stay-awake-on-the-pc-cable-2026-12-21) describes the script.

## Part 2: hands needed, one sitting of about 45 minutes

The written waits add up to about 30 minutes; plan for 45 with the cable pulls, the commands and the start in step 9.

Someone sits at the phone. Cues are chimes on the PC with spoken words: 1 = next step, 2 = check finished,
3 = stop. river-usb-awake runs, as at the end of part 1. If the phone restarted since, start that script again
(fixes page) and do step 1 again without its last two commands. Then, with the cable in:

```sh
R "$T setup"
R 'systemctl start river-lowbatt.timer'
R "$G status"                              # must say ok, USB=in, dry=1, timer: active
```

5. **Hands: pull the cable out of the phone.** Wait **40 s**, so that river-usb-awake sees it. Dry run with a raised
   threshold:

   ```sh
   R "$T conf 1 4300000"
   R "$G check"
   ```

   Expected: `LOW: ... USB=out`, 5 s later `second reading: LOW: ...`, then `DRY RUN: would power off now`. The timer
   may add a check of its own; it is dry too.

6. **Hands: put the cable back in the phone, and pull its other end out of the PC.** `R "$G status"` must still say
   `USB=out`. Then **plug it into the PC**: it must say `USB=in`. **Pull it out of the phone again.**
   Wait **40 s**: river-usb-awake looks every 30 s and may hold its sleep blocker until then.
   This shows that a cable without power counts as no USB. It does not test a PC that is switched off.

7. Back to sleep, for real, at the normal threshold. The battery must be at 3.80 V or more:

   ```sh
   R "$T conf 0 3650000"
   R "$G status"                           # must say ok, USB=out, threshold=3650000, dry=0
   R "$T sleep"
   ```

   `REFUSED: a sleep blocker is held` means that river-usb-awake has not let go yet: wait 30 s and repeat the last
   command. `trial suspend refused` in the log means that the suspend was refused after the command returned.

   Leave the phone alone for **8 min**. **Hands: then press Power once**, and unlock if needed. Wait **4 min**, so
   that one more check runs, and keep the screen on.

   ```sh
   R "$LOG"
   ```

   Expected: at least two checks, each followed by `suspend again: own wake`. After the press the phone stays on, and
   the next check says `stay awake: ...`.

8. **The one live power-off.** The cable stays out. Save anything open on the phone.

   ```sh
   R "$T conf 0 4300000"
   R "$G status"                           # must say LOW, USB=out, threshold=4300000, dry=0
   R "$T sleep"
   ```

   The phone sleeps, wakes by its alarm within about 3 minutes and powers off. If the timer runs before the sleep
   command, that command may be refused and the phone powers off from awake: that also counts for the power-off, but not for the wake from sleep.
   **Hands: watch the screen and do not press anything.** After **5 min** `ssh $O user@$H true` must fail.

   Leave it alone for another **10 min** with the cable out. It must stay off: on 2026-12-23 it was found to have started
   by itself after the flat battery, and the cause is open.

9. **Hands: plug the cable in, then press Power** if the phone does not start by itself (note which). A real
   start shows the boot screen; a phone that was only asleep lights up at once. After **90 s**:

   ```sh
   R 'journalctl -b -1 -t river-lowbatt -n 10 --no-pager'
   R 'journalctl -b -1 -n 15 --no-pager'
   R 'uname -r; ls /run/river-lowbatt.conf /run/river-lowbatt-trial; systemctl --failed --no-pager'
   ```

   Expected: `POWEROFF: battery low twice, no USB` without `forcing`, then an orderly shutdown to the end;
   riverX12; both `/run` paths gone; no failed unit.

If the phone is still on 5 minutes after step 8 began: press Power, run `R "$T undo"`, and read the log.

After step 9 nothing of the trial is left and river-usb-awake is gone too. If the cable stays in the PC, copy and start
it again as on the fixes page.

## Separate check: PC switched off

With the PC off and the cable in, a check should log `USB=out`. This is the case of the flat battery of 2026-12-21, so
it uses the real guard at its normal threshold: it logs the same line, puts the phone back to sleep and still powers it
off below 3.65 V. **Never do this with a dry copy.**

- Battery at rest 3.80 V or more. If the port keeps the bit set but feeds little, the guard does not power off.
- The PC stays off for 10 minutes, and the whole check ends within 30 minutes. Do not do it overnight.
- river-usb-awake is stopped, so that the guard always puts the phone back to sleep, whatever the bit says.

Do step 1 again, then:

```sh
R "$T conf 0 3650000"
R 'systemctl start river-lowbatt.timer'
R 'systemctl stop river-usb-awake'         # an error is fine if it does not run
R "$G status"                              # must say ok, V=3800000 or more, threshold=3650000, dry=0
R "$T sleep"
```

**Hands: switch the PC off, leave the cable in, and switch it on again after 10 minutes. Then press Power on the
phone.** Set the shell variables from [Before the trial](#before-the-trial) again and read the log:

```sh
R 'journalctl -b -t river-lowbatt -n 40 --no-pager'
R "$T undo"
```

Expected for the time the PC was off: `ok: ... USB=out`, each followed by `suspend again: own wake`. `USB=in` means that
the port still gives power with the PC off, and the check shows nothing about an unpowered port. If the phone stayed awake after
the port lost power, `stay awake:` gives the reason; the `USB=` value counts all the same.
Then start river-usb-awake again as at the end of part 1.

## Afterwards

- The trial passes when steps 1 to 9 gave the expected lines. Write the results here with the date, and the script's
  SHA-256 from that day.
- Installing the guard changes `/usr/local/sbin` and `/etc/systemd/system`. That needs Alexander's own yes. A shorter
  timer or another threshold is not part of the installed version.
