# River low-battery guard: the short trial

Prepared 2026-12-24. **Part 1 (cable in, no hands) passed on riverX12 the same day, and so did part 2**, with hands: dry check, then a clean power-off about 18 s after the pull, unforced; started with Power, raised limit gone. Two tries before it stopped at once: the phone had just started, and
an open SSH login holds a sleep blocker, so the sleep now starts from a unit of its own. It shortens the
[full trial](river-lowbatt-phone-trial.md) from about 45 minutes of hands to about 5. The guard and the trial copy are
unchanged: the script compares their SHA-256 with that page and refuses other versions.

| Full trial | Here |
| --- | --- |
| Steps 1, 2: values, raised limit with USB | `cable-in`, no hands |
| Step 3: a sleep blocker stops root | `cable-in`, no hands |
| Step 4: wakes from sleep by its own alarm | `cable-in`, no hands, and **for real**, not dry |
| Step 5: dry check with the cable out | `hands` |
| Step 6: a cable without power counts as no USB | left out |
| Step 7: back to sleep, on battery | the same code runs in `cable-in` with the cable in; on battery left out |
| Step 8: power-off | `hands`, from awake instead of from sleep |
| Step 9: start and logs | `hands` |

**Why sleep can be tested with the cable in.** With USB power the guard never powers off. If the stay-awake script is stopped, it still
puts the phone back to sleep. So the real guard can run at its normal 3.65 V with nobody there.

## 1. Cable in, no hands, about 16 minutes

```sh
build/handson/lowbatt/lowbatt.sh cable-in
```

riverX12 must run, without a charger module, and nothing else may use the phone. It is silent. It ends with
`RESULT cable-in: PASS` and starts the stay-awake script again.

The phone sleeps for up to 3 minutes at a time and wakes by itself. After 12 minutes a second timer ends the test and keeps the
phone awake; it repeats every minute in case one attempt meets a suspend. If the phone still does not answer, it needs
one press of Power, then `lowbatt.sh undo`. The cable feeds it meanwhile, so the battery does not run down.

## 2. Hands, about 5 minutes

Only after part 1 passed. Start it when the person is at the phone; the cues are chimes, voice and text (`QUIET=1`: text only).

```sh
build/handson/lowbatt/lowbatt.sh hands seated
```

| Cue | Hands |
| --- | --- |
| 1 | Pull the cable out of the phone and leave it out |
| - | Watch. The phone switches itself off within a minute. Press nothing |
| 1, about 2 minutes later | Press **Power once, briefly**. Lock screen: the phone is still on, so only plug the cable in; the test ends there. Still dark: hold **only Power** until the phone starts, then plug the cable in. If the short press already starts it (start logo), just wait and plug in |
| 2 | Finished |
| 3 | Something was not as expected; the voice says what to do |

- The short press comes first because the PC cannot see the phone without the cable. If a check stopped the power-off,
  the screen may be dark with the phone still on, and holding Power could reset it.
- Pressing Power before plugging in shows that the button starts the phone, not the cable.
- Once the cable is out, the phone goes on alone: a dry check at 4.30 V, and only if that says `would power off now`,
  the same check for real. Wi-Fi is not needed.
- **To stop it, put the cable back in**: with USB power the guard does not power off.
- If the cable is not pulled within 3 minutes, nothing happens.
- The raised limit is in `/run` and is gone after the power-off.
- If the phone starts by itself before the button is pressed, say so. That could be the open self-start of 2026-12-23
  or the [restart hang](river-shutdown-hang.md).

Expected in the log of the previous start: `DRY RUN: would power off now`, `POWEROFF: battery low twice, no USB`, no `forcing`, and an orderly
end. The script checks these, that the raised limit is gone, and that riverX12 runs.

## What this does not show

- A power-off straight from sleep, as in daily use. Waking and powering off are each shown, but not in one go.
- Going back to sleep on battery, a cable without power, and the PC switched off. They stay in the full trial.
- That the phone stays off for long: about 1.5 minutes here, 10 in the full trial.
- The real 3.65 V limit on an empty battery.

Installing the guard still needs its own yes.

## Tests on the PC

`python3 build/handson/lowbatt/test_lowbatt_short.py`: 16 tests, about 2 s, with recorders in place of systemd and a made-up
phone. They cover the order dry then live, no live check without a pull or after a replug, the end timer before the first sleep,
refusals, clean-up, failed results, and that no sound or network program is called.

```text
ee2728c10fce627549ef4334f9cffa38ad05004e42999da0c873b31dba2306ac  lowbatt.sh
16980344b1a1aa3b55cfca7dd5dde4333c972bdd5e5f14bff67ce6ec1d6a90cf  lowbatt-phone.sh
```
