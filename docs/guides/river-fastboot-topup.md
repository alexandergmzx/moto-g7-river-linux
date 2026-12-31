# Topping up river's battery in Motorola's fastboot

**Since 2026-12-24 this lab's River charges by itself under Linux** from an awake PC, since
2026-12-31 also from wall chargers ([how](charging.md)), so it needs this page only below 3.40 V at rest, where that charging does not start.
Nura's own kernel still has no charger driver: there the cable only powers the phone, and Motorola's own fastboot is the way to charge it. A top-up means restarting the phone
into that screen, leaving it on the cable for 45 to 95 minutes, and starting Linux again.

Nothing is flashed or erased. The phone is offline the whole time: no calls, messages, alarms
or SSH. Tested on one Moto G7 (XT1962-4) only; do not assume another phone charges there.

## When to do it

Go by **voltage**. The percentage of the current kernel follows it since 2026-12-30, but has been checked at rest only once. On older
kernels it stays at its boot value.

| Resting voltage | What to do |
| --- | --- |
| Below 3.75 V | Stop tests and top up now |
| Below 3.80 V | Top up before installing or changing anything on the phone |
| Below 3.85 V | Too low to start an unplugged test |
| Below 4.05 V | Top up before a night on battery (the lab's own target) |
| About 4.07 to 4.09 V | As full as this method gets; about 80 % of the battery's design capacity |

The first three limits come from the [battery rule](../../devices/river/approvals/README.md#battery-rule-since-2026-12-12).

## What you need

- The phone running Linux, and a USB cable to a PC with `fastboot`.
- SSH to the phone, or its terminal app, and your own sudo password.
- About an hour in which you do not need the phone.

## Steps

1. Plug the phone into the PC and note the voltage. From the repo on the PC (this only reads):

       scripts/river-battery-check.sh

   Or on the phone, on a kernel with the gauge driver such as river29 (the answer is in
   microvolts, so `3982000` is 3.982 V):

       cat /sys/class/power_supply/qcom-qg/voltage_now

   The script may end with `REFUSE (write)`; read the reason it gives:

   - `V_est below 3.80 V`: too low for changing things on the phone. Go on with the top-up.
   - `battery above 42 C`: do not charge it now. Let it cool down and read again.
   - `no USB power`: the cable is not supplying the phone. Fix that first, or it will not charge.

2. Save your work on the phone, then restart it into Motorola's fastboot. No keys are needed.
   On the phone, or over SSH:

       sudo reboot bootloader

3. On the PC, check that it is the right screen:

       fastboot getvar product     # product: river

   `product: lk2nd-msm8953` means you are in lk2nd, the other fastboot. All the charging
   recorded here was in Motorola's. Run `fastboot reboot` and start again at step 2.

4. Read the phone's screen. It should say **"Battery OK (Charging)"**. If it does not mention
   charging, check the cable and the USB port before you walk away.

5. Leave it on the cable for 45 to 95 minutes. **Do not press Power:** on this screen it
   selects START and boots the phone, which ends the charge. The text changes to "Battery OK"
   when charging has finished.

6. Start Linux again, from the PC:

       fastboot reboot

   Use this command rather than another way out. `reboot bootloader` leaves a note in the
   phone, and `fastboot reboot` clears it. Otherwise the next ordinary restart stops in
   fastboot again.

7. When Linux is back, wait about half a minute and read the voltage as in step 1. This is the
   only real proof that it charged. Write both values down.

## What to expect

Voltages are at rest, with the cable in, before and after:

| Date | Time in fastboot | Before | After |
| --- | --- | --- | --- |
| 2026-12-10 | 10.5 min | 4.006 V | 4.051 V |
| 2026-12-10 | 95 min, charging had finished | 4.046 V | 4.092 V |
| 2026-12-17 | not recorded | 3.99 V | 4.076 V |
| 2026-12-18 | 40 min | 3.98 V | 4.07 V |
| 2026-12-23 | 45 min | 3.444 V (1 %) | 3.712 V |
| 2026-12-23 | 66 min | 3.712 V | 3.778 V |
| 2026-12-23 | about 96 min | 3.778 V | 3.847 V |
| 2026-12-23 | 45 min | 3.829 V | 3.891 V |

In the first row the battery was still recovering from an hour unplugged, so part of that rise
is not charge. Sources: [charging log](../../devices/river/logs/2026-12-10-charging-and-sleep.txt)
and the [timeline](../../devices/river/device.md).

From nearly empty, about 3.5 hours reached only about half (3.847 V). The voltage jumps early and then climbs
slowly, so do not plan from the first round.

Not measured: the charging current, and how the bootloader decides to stop.

## Together with a partition backup

A visit to fastboot is a good moment for a [backup](backups.md). On 2026-12-18 the lab did both
in one go, backup first. The script for it is a local tool that is not in this repo; its order was:

1. Read the battery; continue only at 3.80 V or more with the cable in.
2. `sudo reboot bootloader`, wait for `product: river`.
3. Start lk2nd from memory with `fastboot boot` and wait for `product: lk2nd-msm8953`.
   Nothing is written. Motorola's fastboot cannot read partitions; lk2nd can.
4. `scripts/backup-modem.sh river`, which only reads.
5. `fastboot continue` back to Linux, check that the expected kernel is running, and read the
   battery again.
6. `sudo reboot bootloader` once more, and leave it to charge.

The backup of 58 partitions took about a minute and a half. The script ends when charging
starts: `fastboot reboot` and the last voltage reading are still yours to do.

## Safety

- Type only the commands shown here. Never use `flash`, `erase` or `set_active` for a top-up.
- Stop if the phone or battery is unusually hot, swollen or smells. Unplug it.
- **After an experiment with the charger chip, do not leave it charging alone** until its
  settings are confirmed back to normal. The limits are in the
  [watchdog record](../../devices/river/approvals/river29-watchdog-bite.md).

## What can go wrong

| What you see | Likely cause | What to do |
| --- | --- | --- |
| `fastboot getvar product` keeps waiting for a device | Phone not in fastboot, or a bad cable or port | Look at the phone's screen; try another cable or port |
| Linux is running when you come back | Power was pressed, or the phone restarted | Read the voltage; repeat from step 2 if it is too low |
| The next restart stops in fastboot | The stored note was not cleared | `fastboot reboot` |
| Voltage did not rise | It was already full, or it did not charge | Near 4.09 V it is full. Otherwise check for "Charging" on the screen and try another port; if it repeats, stop and find out why |
