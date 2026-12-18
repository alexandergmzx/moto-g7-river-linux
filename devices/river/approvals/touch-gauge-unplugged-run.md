# River touch-gauge unattended unplugged run

Alexander chose on 2026-12-17 to run the first unplugged test of the touch-gauge kernel as
an unattended run: he pulls the USB cable when leaving and plugs it back on return. He
approved the plan with its new stop-hook behaviour (below) on the same day. It replaces the
15-minute attended first run planned earlier.

## Verified build

RAM boot only. Release `7.1.3-river29-touch-gauge-g8437cb0261ec-dirty`, the gap-gauge build
(empty or failed gauge FIFO windows are discarded instead of extrapolated).

| File | SHA-256 |
| --- | --- |
| `build/overnight/gap-gauge-1/ramboot-7.1.3-river29-touch-gauge-g8437cb0261ec-dirty.img` | `22836cc746f2883b33bce1e65df16e38ea7bbf20026bc34da9e8f1e9c5ac9555` |
| [`scripts/river-unplugged.sh`](../../../scripts/river-unplugged.sh) | `79737b24681f07b184cb56c82e6288e4d3c9e530609757d936cef40270bf3e49` |
| [`scripts/river-batt-guard.sh`](../../../scripts/river-batt-guard.sh) | `8be6d59daa71e3a99666d2550b5c789ad7a76175e581cfa8e9cac5a804d92a86` |

The first run used the script above. A later revision (`a29312a8508e5b8a1dbf2b4a752f1d6cee34893e7a73193885901977e9528c20`) blanks
the screen again after a wake that turned it on; the rehearsal showed a non-RTC wake doing that.

Host tests: [unplugged run](../../../tests/river-thermal/test_unplugged_run.py) and
[guard](../../../tests/river-thermal/test_battery_guard.py), under dash and BusyBox ash.

## Procedure

The run unit starts on USB and waits (ARMED). On two USB readings below 4.5 V one second
apart it checks the start floor, buzzes twice, blanks the panel and measures:

| Phase | Seconds |
| --- | --- |
| awake, screen off | 480 |
| sleep (RTC wake) | 120 |
| awake | 180 |
| sleep | 540 |
| awake | 180 |
| sleep | 900 |
| awake | 120 |
| then park: awake 60, sleep 540, repeated | until USB returns |

The sleep lengths sit on both sides of the gauge FIFO fill time (614.4 s). Before and after
each sleep it saves the gauge follow state and the suspend counters; a 1 s sampler logs
current, charge counter, USB ADC, capacity and panel state. When USB returns it turns the
panel on, buzzes twice and stays awake until the PC stops it.

## Protection

- The [battery guard](../../../scripts/river-batt-guard.sh) runs as its own unit for 6 h
  of awake time: stop below V_est 3.75 V; power off below 3.65 V twice with no USB, after 6
  failed reads with no USB, or after 3 hot samples with no USB.
- New: the run unit's stop hook powers the phone off if the unit stops for any reason while
  two USB ADC readings one second apart are below 4.5 V. With USB present or an unreadable
  ADC it does nothing.
- The unit holds a sleep inhibitor, so only its own timed sleeps suspend the phone; it sets
  an RTC alarm in every awake window as a second net.
- Start floor V_est 3.95 V on USB. The PC is kept from sleeping while armed.
- Unprotected: a sleep that no alarm ends (about 1 % an hour) and a reset that lands on
  river29 on battery.

## Pass and stop

Per sleep: suspend count and gauge resumes up by one, no re-anchor, `sleep_ms` within 5 s
of the suspended time; the sleep current from `sleep_uah` over `sleep_ms` is the result
(30.6 mA measured on river3 for comparison). Awake windows: kernel counter against the
integrated 1 s current (`scripts/river-gauge-compare.py --phone`). Run level: no guard trip,
no foreign suspend, USB return seen. Expected cost for 2 hours: about 3 %.

## Rehearsal

On USB with a fake USB reading, 2026-12-17:

- Accelerated schedule: every phase, the panel control from the root unit, the return and the
  stop all worked; the stop hook declined to power off with USB present.
- Real schedule: the 120 s, 900 s and park 540 s sleeps woke on time; the first 540 s sleep
  ended after 218 s through a non-RTC wake that turned the screen on. The guard logged only
  `ok`. A unit with a 300 s runtime limit was still active after the 540 s sleep: unit limits
  count awake time only.
- Gauge: after the 900 s sleep the gauge re-anchored on a good OCV before booking the sleep,
  so `sleep_ms` stopped growing; sleeps the PMIC spends in its S3 state come back empty and
  are not booked either. Awake-window comparisons stay valid (a re-anchor splits the window).
  A driver change that books the sleep before re-anchoring is prepared, not yet built.

## Outcome

2026-12-18: unattended run, 56 minutes on battery, the full schedule plus one park cycle; the
return was seen after a Power press (plugging USB in did not wake the phone from sleep).

| Window | Kernel counter | Integrated 1 s current |
| --- | --- | --- |
| awake, screen off, 460 s | -14.70 mAh | -14.38 mAh |
| awake, 123 s | -4.39 mAh | -4.34 mAh |
| awake, 123 s | -4.43 mAh | -4.24 mAh |
| awake, 122 s | -4.47 mAh | -4.32 mAh |

| Sleep | `sleep_uah` | Mean current |
| --- | --- | --- |
| 120 s | -2.83 mAh | 84 mA |
| 540 s | -12.75 mAh | 85 mA |
| 900 s | -20.73 mAh | 83 mA |
| 540 s (park) | -12.66 mAh | 84 mA |

On battery no re-anchor happened and every sleep was booked. The counter reads 1 to 4.5 %
above the integrated current while awake. The s2idle current on this full system (Phosh,
Wi-Fi, audio) is about 84 mA against 113 mA awake with the screen off, far above the 30.6 mA
measured on a lean test kernel on 2026-12-10. Total 90 mAh in 56 minutes; V 4.076 V before,
4.009 V after on USB at 0 mA. Guard: 164 `ok` rows, no trip.
